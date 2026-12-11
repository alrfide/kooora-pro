"""Per-club hub aggregation (Iteration 53).

One club, organised on its own: profile (with TheSportsDB metadata
when a sync has stored it), its squad, upcoming fixtures, recent
results and honest statistics computed ONLY from stored records.
Nothing is invented: a club with no stored lineups returns an empty
squad with a note, and statistics cover exactly the stored finished
matches listed in the response.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from datetime import datetime, timezone
from typing import Any, Callable

from services.api.providers.identity import team_key
from services.api.textutil import fold_search

FINISHED = {'FT', 'AET', 'PEN'}
GOAL_TYPES = {'goal', 'penalty_goal'}

# A not-started record whose kickoff is older than this is not an
# upcoming fixture: it is a stale import (live 2026-12-05, audit
# cycle 211: every Serie A / La Liga hub listed its 2024-25
# final-day match — 2025-05-23/24/25, status NS, no scores — as the
# first "upcoming" fixture). 48h of grace covers late kickoffs,
# provider lag and matches postponed yesterday that are still NS.
STALE_FIXTURE_GRACE_SECONDS = 48 * 3600


def _kickoff_epoch(value):
    """Epoch seconds for an ISO kickoff string, or None if unparseable."""
    if not value:
        return None
    try:
        text = str(value).strip()
        if text.endswith('Z'):
            text = text[:-1] + '+00:00'
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    except ValueError:
        return None


def _name_key(name) -> str:
    """Identity key for a player name: case- and diacritic-folded.

    Audit cycle 251 (live 2026-12-06): Bayern's hub listed the same
    player twice — 'Aleksandar Pavlovic' and 'Aleksandar Pavlović',
    'Hiroki Ito' and 'Hiroki Itō' — because the squad merge keyed on
    the exact casefolded spelling, while ESPN lineups drop diacritics
    and TheSportsDB keeps them. Two spellings of one person are one
    slot; appearances sum. This folds ONLY the merge key — the kept
    display name is untouched — and it is hub-squad-local. (Audit
    cycle 261 withdraws the old contamination example that stood
    here: Guimarães, Tzolis and Konsa are genuine Arsenal 2026-27
    signings, Bernardo Silva a genuine Real Madrid one, and
    Dortmund's Nwaneri, Veerman, Fábio Silva and Konstantelias
    genuine Dortmund ones — summer-2026 transfers the audit had not
    checked, not contamination. There was no contamination to
    filter; the real duplicate class is short-vs-full names, handled
    by _short_form_duplicate.)
    """
    text = re.sub(r'\s+', ' ', str(name or '').strip()).casefold()
    folded = unicodedata.normalize('NFKD', text)
    return ''.join(ch for ch in folded
                   if not unicodedata.combining(ch))


def _short_form_duplicate(a: dict, b: dict) -> bool:
    """True when two squad entries are the same person under a short
    vs full name (audit cycle 261, live 2026-12-06): Dortmund's hub
    listed 'Enzo De Pina Duarte Dos Santos' (ESPN lineups, #44, 0
    appearances) and 'Enzo dos Santos' (TheSportsDB, DOB 2009-01-28,
    Luxembourg) as two slots; both are one player — the full legal
    name vs its short form ('better known as Enzo dos Santos').
    Rule: same first and last folded token, and the shorter token
    set is a subset of the longer one. Guard: if both carry a date
    of birth and they differ, never merge — two different people
    can share a first/last name, and a shared DOB is the
    discriminator a short form cannot fake.
    Mononym branch (audit cycle 290, live 2026-12-07): a player
    carried by ONE name only — 'Estêvão' (ESPN lineups, Chelsea
    #41) vs 'Estêvão Willian' (TheSportsDB, DOB 2007-04-24,
    Brazil), and 'Fermín' (TheSportsDB, DOB 2003-05-11, Spain)
    vs 'Fermín López' (ESPN lineups, Barcelona #7) — is the same
    person too, but the cycle-261 rule refused it: a one-token
    name failed the ``len < 2`` guard, so both clubs showed the
    player twice (Chelsea 24, Barcelona 25). A mononym merges
    only against an exactly two-token name whose first token it
    matches — it cannot swallow a longer legal name — and only
    when the shirt numbers do not contradict each other (both
    numbered, different numbers: two people). The DOB guard
    below still applies. Residual risk, accepted: a mononym and
    a different 'Firstname Lastname' player in the SAME squad
    with no usable DOB/number on either side would merge
    wrongly; the 14-club live scan in cycle 290 found no such
    pair, and the two hits it did find are both one player.
    """
    ta = _name_key(a.get('name')).split()
    tb = _name_key(b.get('name')).split()
    if not ta or not tb or len(ta) == len(tb):
        return False
    short, long_ = (ta, tb) if len(ta) < len(tb) else (tb, ta)
    if len(short) == 1:
        if len(long_) != 2 or short[0] != long_[0]:
            return False
        na, nb = a.get('number'), b.get('number')
        if (na is not None and nb is not None
                and str(na) != str(nb)):
            return False
    else:
        if short[0] != long_[0] or short[-1] != long_[-1]:
            return False
        if not set(short) <= set(long_):
            return False
    da, db = a.get('date_of_birth'), b.get('date_of_birth')
    if da and db and str(da)[:10] != str(db)[:10]:
        return False
    return True

# Famous club-name abbreviations, expanded ONLY in the short-form
# resolver's ref tokens (audit cycle 145) — never in team_key itself,
# so match/player de-dup identity is untouched. 'man' is how fans
# type Manchester, 'utd'/'u' how they type United; without the
# expansion 'man-city'/'man-utd'/'man-u' 404'd live although both
# Manchester clubs' data is healthy.
_REF_TOKEN_ALIASES = {'man': 'manchester', 'utd': 'united', 'u': 'united'}

# Famous club nicknames, mapped to the club's canonical tokens
# (audit cycle 168, verified live 2026-12-04): fans type 'wolves',
# 'spurs', 'gunners' ... and 25 of them 404'd on both surfaces
# although the clubs' data is healthy (legal forms 200 with real
# squads). A nickname is neither a subset of the stored name's
# tokens nor the club's initials, so both the cycle-103 subset rule
# and the cycle-103 initialism missed it. The nickname expands here,
# in the REF tokens only — never in team_key itself, so match/player
# de-dup identity is untouched — and the expanded tokens go through
# the same subset + one-team_key guard, so a nickname whose expanded
# tokens match two clubs (or none) stays unresolved instead of
# guessing. Values are team_key forms of the legal names
# ('brighton hove albion', 'bournemouth' with generic 'afc' already
# dropped). Every entry was verified live before inclusion: the
# nickname 404'd, the legal form 200'd, and a '<legal>-fc' probe
# 200'd (the probe exercises the same subset path with the exact
# expanded tokens, proving the guard passes in the live store).
# Deliberately NOT mapped: 'eagles' — it already resolves live to
# Go Ahead Eagles via the subset rule, so mapping it to Crystal
# Palace would steal a working resolution.
# Cycle 176 (2026-12-04) adds three world-famous nicknames beyond
# England, same live verification: 'barca' (legal form 200, squad
# 23), 'juve' (200, squad 23), 'atleti' (200, squad 24). 'barca'
# passes the one-key guard live because Barcelona SC shares the
# 'barcelona' team_key ('sc' is generic), so both Barcelonas are
# one key; 'atleti' has no live collision — Atlético Mineiro has no
# row in the live store — and the guard fails safe to 404 if one
# ever appears. 'madrid' stays deliberately unmapped: Real Madrid
# and Atlético Madrid share the token, so it is ambiguous like
# 'paris' (asserted in test_team_hub_identity.ShortFormHubTests).
# Cycle 177 adds eight more world-famous nicknames beyond England,
# same live verification (nickname 404, legal form 200 with a real
# squad, '<legal>-fc' probe 200): 'merengues' (Real Madrid 24),
# 'rossoneri' (AC Milan 24), 'giallorossi' (AS Roma 21),
# 'partenopei' (Napoli 19), 'bianconeri' (Juventus 23), 'bvb'
# (Borussia Dortmund 25), 'blaugrana' (Barcelona 23), 'viola'
# (Fiorentina 22). Deliberately NOT here: 'nerazzurri' — its
# expanded tokens {'inter'} match TWO team_keys live ('inter' and
# 'inter miami'), so the subset guard refuses it (the '<legal>-fc'
# probe 'inter-fc' 404s live for the same reason while 'inter'
# itself 200s via the exact-name match). It lives in
# _EXACT_TEAM_ALIASES instead, targeting the single canonical key
# 'inter' that Inter Miami can never match ('inter miami').
_NICKNAME_ALIASES = {
    'wolves': 'wolverhampton wanderers',
    'spurs': 'tottenham hotspur',
    'gunners': 'arsenal',
    'toffees': 'everton',
    'hammers': 'west ham united',
    'magpies': 'newcastle united',
    'seagulls': 'brighton hove albion',
    'villans': 'aston villa',
    'cottagers': 'fulham',
    'bees': 'brentford',
    'cherries': 'bournemouth',
    'foxes': 'leicester city',
    'saints': 'southampton',
    'tractor boys': 'ipswich town',
    'black cats': 'sunderland',
    'peacocks': 'leeds united',
    'red devils': 'manchester united',
    'clarets': 'burnley',
    'hornets': 'watford',
    'baggies': 'west bromwich albion',
    'blades': 'sheffield united',
    'canaries': 'norwich city',
    'rams': 'derby county',
    'swans': 'swansea city',
    'bluebirds': 'cardiff city',
    # Cycle 176: world-famous nicknames beyond England.
    'barca': 'barcelona',
    'juve': 'juventus',
    'atleti': 'atletico madrid',
    # Cycle 177: eight more world-famous nicknames beyond England.
    'merengues': 'real madrid',
    'rossoneri': 'milan',
    'giallorossi': 'roma',
    'partenopei': 'napoli',
    'bianconeri': 'juventus',
    'bvb': 'borussia dortmund',
    'blaugrana': 'barcelona',
    'viola': 'fiorentina',
    # Cycle 178: six more world-famous nicknames (live-verified:
    # nickname 404 on both surfaces, legal form 200 with a real
    # squad, '<legal>-fc' probe 200 for each). Keys use spaces, not
    # hyphens: find_team looks them up by team_key(ref), which
    # normalises hyphens to spaces ('tractor boys', 'red devils')
    # and drops generic tokens, so 'the-old-lady' keys as 'old lady'
    # ('the' is generic).
    'los blancos': 'real madrid',
    'galacticos': 'real madrid',
    'los colchoneros': 'atletico madrid',
    'die roten': 'bayern munich',
    'old lady': 'juventus',
    'la vecchia signora': 'juventus',
    # Cycle 179: eleven more world-famous nicknames (live-verified:
    # nickname 404 on both surfaces, legal form 200 with a real
    # squad, '<legal>-fc' probe 200 for each). 'bayern' already
    # resolves via the subset rule, so it needs no entry.
    # Deliberately NOT here: 'sky-blues' and 'celestes' — each is
    # shared by two clubs in real life (Man City + Coventry City;
    # Man City + Celta Vigo), so neither may be forced onto one.
    # Values are team_key-shaped (cycle-178 lesson, re-learned
    # here by TDD): 'paris saint germain' with SPACES — the value
    # is split on whitespace only, so 'saint-germain' would stay
    # one hyphenated token and never match — and 'schalke' with
    # NO '04', because team_key drops digit-only tokens (the
    # stored key of 'Schalke 04' is just 'schalke').
    'azulgrana': 'barcelona',
    'citizens': 'manchester city',
    'schwarzgelben': 'borussia dortmund',
    'les parisiens': 'paris saint germain',
    'phoceens': 'marseille',
    'granata': 'torino',
    'neroverdi': 'sassuolo',
    'toon': 'newcastle united',
    'royal blues': 'schalke',
    'werkself': 'bayer leverkusen',
    'ajacieden': 'ajax',
}

# Exact short-form aliases, mapped to the club's canonical team_key
# (audit cycle 175, verified live 2026-12-04): a famous name whose
# tokens can NEVER reach its club through the subset rule — the ONLY
# entry is 'athletic bilbao' for Athletic Club. 'bilbao' is a city
# token absent from the legal name, so the cycle-103 subset rule
# misses it; 'club' is a generic token dropped by team_key, so the
# only subset-reachable token set is {'athletic'} — shared by every
# Athletic (Charlton, Dover, Oldham, Wigan...) and refused by the
# one-team_key guard (the '<legal>-fc' probe 404s for the same
# reason); and it is neither a nickname nor an initialism. The alias
# maps the exact ref key to the club's canonical team_key and
# resolves to a stored row with that key — never in team_key itself,
# so match/player de-dup identity is untouched. Variant spellings
# share the key, so the first row is the club (same rule as the
# multi-row Leverkusen case).
# The alias is AUTHORITATIVE (audit cycle 184): when the mapped
# club is absent from the store the ref resolves to None — it must
# NOT fall through to the subset rule, which can only resolve it to
# a DIFFERENT club sharing a token (proven by TDD: 'inter-milan'
# fell through to Inter Miami CF in a store without Inter).
_EXACT_TEAM_ALIASES = {'athletic bilbao': 'athletic',
                        # Cycle 177: 'nerazzurri' (Inter) cannot live in
                        # _NICKNAME_ALIASES — its expanded tokens
                        # {'inter'} match two team_keys live ('inter'
                        # and 'inter miami'), so the subset guard
                        # refuses it. The exact table maps the verbatim
                        # ref key to the single canonical key 'inter',
                        # which Inter Miami can never match (it keys
                        # 'inter miami').
                        'nerazzurri': 'inter',
                        # Cycle 184: 'inter' (Inter) — the entry is
                        # keyed 'inter', NOT 'inter milan', because
                        # team_key ALREADY folds 'inter milan' (and
                        # 'internazionale milano') to 'inter' via
                        # _NAME_ALIASES, so by the time find_team
                        # looks the exact table up, ref_key IS
                        # 'inter'. An entry keyed 'inter milan'
                        # would never be consulted. It is safe:
                        # plain 'inter' never reaches this code
                        # (the stored-id early return catches it),
                        # so the entry only fires for the folded
                        # aliases — and its target 'inter' can never
                        # match 'inter miami'. Without it the subset
                        # guard refuses (token {'inter'} matches two
                        # keys live) so 'inter-milan' 404'd on both
                        # surfaces although the data is healthy
                        # ('inter' 200, squad 23, played 152) — and
                        # in a store without Inter it mis-resolved
                        # to Inter Miami CF.
                        'inter': 'inter'}


def _club_variants(connect: Callable, team: dict, *, conn=None) -> tuple[list[str], set[str]]:
    """Every stored identity of one club: (team ids, canonical keys).

    Club identity is NOT a single display name in this platform: the
    primary store keys team rows by the raw name each provider used
    first (``save_match`` inserts-or-ignores by name slug), and
    providers disagree — ESPN's Serie A vocabulary says 'Inter', its
    UEFA vocabulary says 'Internazionale'; Ligue 1 says 'Monaco',
    UEFA says 'AS Monaco'. The same club therefore fragments into
    several team rows, each holding only its own matches, while
    lineup/event records are stored under whichever spelling the
    source used. Matching stored records by exact name against ONE
    resolved row made every record filed under a sibling spelling
    invisible (the 'Inter' hub returned an empty squad while the
    'Internazionale' hub held all 23 players). Identity here is the
    canonical ``team_key`` — the same key the de-duplication layer
    uses — so every spelling that keys alike is one club.
    """
    keys = {team_key(team.get('name'))}
    ids = [team['id']]
    if conn is not None:
        # Audit cycle 248: build_team_hub passes its one shared
        # primary connection instead of opening a fresh one here.
        rows = conn.execute('SELECT id, name FROM teams').fetchall()
    else:
        with connect() as c:
            rows = c.execute('SELECT id, name FROM teams').fetchall()
    for row in rows:
        row = dict(row)
        if row['id'] == team['id']:
            continue
        if team_key(row.get('name')) in keys:
            ids.append(row['id'])
    return ids, keys


def _key_matches(value: Any, keys: set[str]) -> bool:
    return team_key(value) in keys


def _slug(name: str) -> str:
    return str(name or '').strip().lower().replace(' ', '-')


def find_team(connect: Callable, team_ref: str, *, conn=None):
    """Resolve a hub reference: stored team id, slug or display name.

    ``conn`` (audit cycle 248): an already-open primary connection
    (build_team_hub shares one across the whole hub build); when it
    is None one is opened here, as before.
    """
    ref = str(team_ref or '').strip()
    if not ref:
        return None
    if conn is not None:
        return _find_team_in(conn, ref)
    with connect() as c:
        return _find_team_in(c, ref)


def _find_team_in(c, ref: str):
    """The resolution queries, against an already-open connection."""
    candidates = [ref]
    if not ref.startswith('team:'):
        candidates.append('team:' + _slug(ref))
    candidates.append('team:' + _slug(ref.removeprefix('team:')))
    for candidate in dict.fromkeys(candidates):
        row = c.execute('SELECT id, name, country, logo FROM teams WHERE id=?',
                        (candidate,)).fetchone()
        if row:
            return dict(row)
    row = c.execute('SELECT id, name, country, logo FROM teams WHERE LOWER(name)=LOWER(?)',
                    (ref,)).fetchone()
    if row:
        return dict(row)
    # Short-form resolution (audit cycle 103, verified live
    # 2026-12-03): the ref's canonical tokens may be a strict
    # subset of one stored club's tokens — 'roma' for 'AS Roma'
    # (prefix), 'ajax' for 'Ajax Amsterdam' (city suffix),
    # 'dortmund' for 'Borussia Dortmund' (sponsor-style prefix).
    # team_key equality alone misses these because the extra
    # tokens are not generic. Resolve ONLY when the matching rows
    # share ONE canonical team_key — they are then variant
    # spellings of a single club ('Bayer Leverkusen' +
    # 'Bayer 04 Leverkusen' both key 'bayer leverkusen', verified
    # live: the first fix 404'd 'leverkusen' because the
    # two-row match looked ambiguous). A bare 'city'/'real'/
    # 'united' shared by clubs with DIFFERENT keys stays
    # unresolved instead of guessing the wrong club.
    #
    # Abbreviation expansion (audit cycle 145, verified live
    # 2026-12-04): 'man-city' and 'man-utd' (and 'man-u') 404'd
    # on both surfaces although the clubs' data is healthy
    # ('manchester-city' squad 22, 'manchester-united' squad
    # 23) — neither 'man' nor 'utd' is a token of the stored
    # names, so the subset rule missed them. The famous
    # abbreviations expand here, in the REF tokens only — never
    # in team_key itself, so match/player de-dup identity is
    # untouched. The one-team_key guard still refuses bare
    # 'man' (both Manchester clubs), 'utd'/'u' (every United).
    # Nickname expansion (audit cycle 168, verified live
    # 2026-12-04): a famous nickname ('wolves', 'spurs',
    # 'gunners', ...) expands to the club's canonical tokens
    # before the subset rule runs — the guard below still
    # refuses when the expanded tokens match two clubs.
    ref_key = team_key(ref.removeprefix('team:'))
    rows = c.execute('SELECT id, name, country, logo FROM teams').fetchall()
    # Exact-alias resolution (audit cycle 175): the ref key matches
    # _EXACT_TEAM_ALIASES verbatim, so resolve to a stored row
    # whose team_key is the mapped target. Authoritative (cycle
    # 184): when the mapped club is absent the ref is unresolved
    # (None) — falling through to the subset rule could only
    # resolve it to a DIFFERENT club sharing a token.
    exact_target = _EXACT_TEAM_ALIASES.get(ref_key)
    if exact_target is not None:
        exact_rows = [dict(r) for r in rows
                      if team_key(r['name']) == exact_target]
        if exact_rows:
            return exact_rows[0]
        return None
    nickname = _NICKNAME_ALIASES.get(ref_key)
    if nickname is not None:
        ref_tokens = set(nickname.split())
    else:
        ref_tokens = {_REF_TOKEN_ALIASES.get(t, t)
                      for t in ref_key.split()}
    if ref_tokens:
        matches = [dict(r) for r in rows
                   if ref_tokens <= set(team_key(r['name']).split())]
        if len({team_key(m['name']) for m in matches}) == 1:
            return matches[0]
    # Initialism resolution (cycle 103): 'psg' for
    # 'Paris Saint-Germain' — the ref is the initials of one
    # club's canonical tokens. Resolve ONLY when exactly one
    # stored club's initials match, so a bare 'fc'/'ac' shared
    # by many clubs never guesses.
    if ' ' not in ref_key and len(ref_key) >= 2:
        initialed = [dict(r) for r in rows
                     if ''.join(t[:1] for t in team_key(r['name']).split()) == ref_key]
        if len(initialed) == 1:
            return initialed[0]
    return None


def _squad_from_lineups(canonical_db, variant_keys: set[str], matches_by_id: dict,
                        *, lineup_rows=None) -> list[dict]:
    """Players with stored appearances for this club (ESPN lineups).

    Lineup records carry the team spelling their source used, so the
    filter is by canonical team key, not exact name — and a player
    whose appearances are split across two spellings of the club
    (e.g. 'Inter' in Serie A lineups, 'Internazionale' in UEFA ones)
    is merged into one slot with summed appearances.

    ``lineup_rows`` (audit cycle 248): pre-read lineup rows from the
    team_hub_snapshot (identical to what source_records returns), so
    build_team_hub reuses its one canonical connection instead of
    opening a second one here.
    """
    try:
        from services.api.seo_pages import build_player_index
        if lineup_rows is not None:
            index = build_player_index(None, matches_by_id,
                                       lineup_rows=lineup_rows)
        else:
            from services.api.persistence import CanonicalStore
            index = build_player_index(CanonicalStore(canonical_db),
                                       matches_by_id)
    except Exception:
        return []
    merged: dict[str, dict] = {}
    for slot in index.values():
        if not _key_matches(slot.get('team'), variant_keys):
            continue
        slot = dict(slot)
        slot['source'] = 'espn-lineups'
        slot.pop('lastmod', None)
        name_key = _name_key(slot.get('name'))
        if not name_key:
            continue
        existing = merged.get(name_key)
        if existing is None:
            # Short-form duplicate (cycle 261): ESPN may spell the
            # player in full in one fixture and short in another.
            existing = next((s for s in merged.values()
                             if _short_form_duplicate(slot, s)), None)
        if existing is None:
            merged[name_key] = slot
            continue
        existing['appearances'] = (existing.get('appearances') or 0) + (slot.get('appearances') or 0)
        existing['starts'] = (existing.get('starts') or 0) + (slot.get('starts') or 0)
        if (slot.get('appearances') or 0) > 0 and not (existing.get('position')):
            existing['position'] = slot.get('position')
            existing['number'] = slot.get('number')
    squad = list(merged.values())
    squad.sort(key=lambda s: (-(s.get('appearances') or 0), str(s.get('name') or '')))
    return squad


def _canonical_players(canonical_db, variant_keys: set[str], *, players=None) -> list[dict]:
    """Squad/bio records stored in the canonical store (TheSportsDB).

    ``players`` (audit cycle 248): pre-read player rows from the
    team_hub_snapshot (identical to list_all_entities('player')),
    so build_team_hub reuses its one canonical connection instead
    of opening another one here.
    """
    try:
        if players is None:
            from services.api.persistence import CanonicalStore
            store = CanonicalStore(canonical_db)
            # One unpaged read, not the old 100-row paging loop (audit
            # cycle 245): on Supabase every search_entities page is a
            # fresh pooler connection (~3s each), so paging 3,095 players
            # cost ~31 connections and ~104s per hub. list_all_entities
            # returns the same rows in one connection; the club filter
            # below is unchanged, so the 2026-11-29 lesson still holds —
            # a club whose players sort past the first 100 rows is found.
            players = store.list_all_entities('player')
    except Exception:
        return []
    out = []
    for item in players:
        attrs = item.get('attributes') or {}
        if not _key_matches(attrs.get('team'), variant_keys):
            continue
        out.append({'id': item.get('id'), 'name': item.get('display_name'),
                    'position': attrs.get('position'),
                    'nationality': attrs.get('nationality'),
                    'date_of_birth': attrs.get('date_of_birth'),
                    'photo': attrs.get('photo'), 'appearances': None,
                    'source': attrs.get('source') or 'thesportsdb'})
    return out


def _team_metadata(canonical_db, team_id: str, *, teams=None) -> dict | None:
    """Team metadata (badge/venue) from the canonical store.

    ``teams`` (audit cycle 248): pre-read team rows from the
    team_hub_snapshot (get_entity shape, sources included), so
    build_team_hub reuses its one canonical connection instead of
    opening one per variant tried here.
    """
    if teams is not None:
        entity = next((t for t in teams if t.get('id') == team_id), None)
    else:
        try:
            from services.api.persistence import CanonicalStore
            entity = CanonicalStore(canonical_db).get_entity('team', team_id)
        except Exception:
            return None
    if not entity:
        return None
    attrs = entity.get('attributes') or {}
    if not attrs:
        return None
    venue = attrs.get('venue')
    venue_location = attrs.get('venue_location')
    if venue and venue_location:
        # Riyadh anomaly: city slot carried the stadium name, so
        # venue_location repeats the venue. Drop the repeating
        # leading segment; keep the honest remainder.
        segments = [s.strip() for s in str(venue_location).split(',') if s.strip()]
        if segments and fold_search(segments[0]) == fold_search(str(venue)):
            segments = segments[1:]
        venue_location = ', '.join(segments) or None
    return {'badge': attrs.get('badge'), 'venue': venue,
            'venue_location': venue_location,
            'formed_year': attrs.get('formed_year'),
            'aliases': attrs.get('aliases') or [],
            'sources': [s.get('source') for s in entity.get('sources', [])]}


def build_team_hub(connect: Callable, canonical_db, team_ref: str,
                   *, now: float | None = None) -> dict | None:
    # Audit cycle 248: the whole hub build shares ONE primary
    # connection (resolve + variants + matches + events) and ONE
    # canonical connection (team_hub_snapshot: lineups + roster +
    # metadata). Before, each step opened its own fresh connection
    # -- ~6 pooler opens at ~3s each, 20.6s per Arsenal hub live.
    # Same queries, same rows, same filters -- only the connection
    # count changes.
    with connect() as c:
        team = find_team(connect, team_ref, conn=c)
        if team is None:
            return None
        team_id, team_name = team['id'], team['name']
        variant_ids, variant_keys = _club_variants(connect, team, conn=c)
        variant_id_set = set(variant_ids)
        placeholders = ','.join('?' for _ in variant_ids)
        rows = [dict(r) for r in c.execute(
            f'''SELECT m.id, m.kickoff, m.status, m.minute, m.home_score,
                      m.away_score, m.source, m.payload, m.home_id, m.away_id,
                      ht.name AS home, at.name AS away, l.name AS league
               FROM matches m
               JOIN teams ht ON ht.id = m.home_id
               JOIN teams at ON at.id = m.away_id
               LEFT JOIN leagues l ON l.id = m.league_id
               WHERE m.home_id IN ({placeholders}) OR m.away_id IN ({placeholders})
               ORDER BY m.kickoff''', (*variant_ids, *variant_ids))]
        # Events are stored under the team spelling their source used;
        # aggregate in Python so every variant spelling of this club
        # counts, not only the resolved row's exact name.
        event_rows = []
        for r in c.execute(
                'SELECT player, type, team, COUNT(*) AS n FROM events '
                'GROUP BY player, type, team'):
            r = dict(r)
            if _key_matches(r.get('team'), variant_keys):
                event_rows.append(r)
    from services.api.persistence import CanonicalStore
    snap_players, snap_teams, snap_lineups = \
        CanonicalStore(canonical_db).team_hub_snapshot()
    matches_by_id: dict[str, dict] = {}
    fixtures, results = [], []
    stats = {'played': 0, 'won': 0, 'drawn': 0, 'lost': 0,
             'goals_for': 0, 'goals_against': 0, 'points': 0}
    form: list[str] = []
    now_epoch = now if now is not None else time.time()
    for row in rows:
        try:
            payload = json.loads(row.pop('payload') or '{}')
        except ValueError:
            payload = {}
        matches_by_id[row['id']] = payload
        row['demo'] = bool(payload.get('demo'))
        is_home = row.get('home_id') in variant_id_set
        # BOTH scores are required for a result: provider records can
        # carry a finished status with one side's score missing, and
        # comparing int > None crashed the hub handler before any
        # response byte (live 2026-11-29: Arsenal hub dropped the
        # connection). A one-sided record cannot honestly contribute
        # W/D/L or goals, so it is listed with the fixtures instead.
        if (row['status'] in FINISHED and row['home_score'] is not None
                and row['away_score'] is not None):
            results.append(row)
            gf = row['home_score'] if is_home else row['away_score']
            ga = row['away_score'] if is_home else row['home_score']
            stats['played'] += 1
            stats['goals_for'] += gf or 0
            stats['goals_against'] += ga or 0
            if gf > ga:
                stats['won'] += 1; stats['points'] += 3; form.append('W')
            elif gf == ga:
                stats['drawn'] += 1; stats['points'] += 1; form.append('D')
            else:
                stats['lost'] += 1; form.append('L')
        else:
            # Only a not-started record can be a stale import: a
            # finished record with a missing score stays listed with
            # the fixtures (2026-11-29 one-sided-score contract), and
            # a live or postponed record's past kickoff is legitimate.
            # An unparseable kickoff fails open.
            kickoff_epoch = _kickoff_epoch(row.get('kickoff'))
            if (row['status'] == 'NS'
                    and kickoff_epoch is not None
                    and kickoff_epoch < now_epoch - STALE_FIXTURE_GRACE_SECONDS):
                continue
            fixtures.append(row)
    results.sort(key=lambda r: r.get('kickoff') or '', reverse=True)
    stats['form'] = form[-5:][::-1]
    scorers: dict[str, int] = {}
    for event in event_rows:
        if event['type'] in GOAL_TYPES and event['player']:
            scorers[event['player']] = scorers.get(event['player'], 0) + int(event['n'])
    top_scorers = [{'player': name, 'goals': n} for name, n in
                   sorted(scorers.items(), key=lambda kv: (-kv[1], kv[0]))[:10]]
    # Squad: lineup-derived players first (they carry real appearances);
    # canonical-store roster records fill in players without appearances.
    squad = _squad_from_lineups(canonical_db, variant_keys, matches_by_id,
                                lineup_rows=snap_lineups)
    known = {_name_key(s.get('name')) for s in squad}
    for extra in _canonical_players(canonical_db, variant_keys,
                                    players=snap_players):
        key = _name_key(extra.get('name'))
        if not key or key in known:
            continue
        # Short-form duplicate (cycle 261): the canonical roster may
        # carry the short form of a player the lineups carry in full
        # ('Enzo dos Santos' vs 'Enzo De Pina Duarte Dos Santos').
        # One slot: enrich the kept entry with the roster's bio
        # fields, don't add a second player.
        dup = next((s for s in squad
                    if _short_form_duplicate(extra, s)), None)
        if dup is not None:
            for field in ('date_of_birth', 'nationality', 'photo'):
                if not dup.get(field) and extra.get(field):
                    dup[field] = extra[field]
            continue
        squad.append(extra)
        known.add(key)
    metadata = None
    for variant_id in variant_ids:
        metadata = _team_metadata(canonical_db, variant_id, teams=snap_teams)
        if metadata:
            break
    profile = {'id': team_id, 'name': team_name, 'country': team['country'],
               'logo': team['logo'] or (metadata or {}).get('badge')}
    if metadata:
        profile['metadata'] = metadata
    return {
        'team': profile,
        'squad': squad,
        'squad_note': None if squad else 'No stored squad data for this club yet.',
        'fixtures': fixtures[:20],
        'results': results[:20],
        'stats': stats,
        'stats_scope': f'Computed from {stats["played"]} stored finished match{"es" if stats["played"] != 1 else ""} only.',
        'top_scorers': top_scorers,
        'sources': sorted({r['source'] for r in rows} | ({'thesportsdb'} if metadata else set())),
        'generated_at': int(now if now is not None else time.time()),
    }
