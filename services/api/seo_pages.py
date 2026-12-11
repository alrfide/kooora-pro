"""Phase 7 (surpass plan): server-rendered deep-link pages + sitemap index.

Iteration 50 shipped shell-level SEO: a single sitemap of SPA query links
(``/?match=`` …) and organisation-level JSON-LD. Phase 7 adds the real
thing — lightweight server-rendered HTML pages with their own URLs:

- ``/match/<id>``   one page per stored fixture (SportsEvent JSON-LD)
- ``/team/<slug>``  one page per team with stored matches (SportsTeam)
- ``/player/<id>``  one page per player with persisted data (Person)
- ``/league/<slug>`` one page per league (SportsLeague, standings + fixtures)

and turns ``/sitemap.xml`` into a sitemap **index** whose children are
``/sitemap-main.xml`` (home, sections and the legacy shell links),
``/sitemap-matches.xml``, ``/sitemap-teams.xml``, ``/sitemap-players.xml``
and ``/sitemap-leagues.xml`` — each far below the 50,000-URL protocol
limit.

Content threshold (plan gate): a page is only *indexable* when it carries
sufficient real stored content —

- matches: real stored fixtures only (``demo`` flag false, source not
  ``demo``). Demo fixtures keep a labelled, ``noindex`` page so existing
  links never break, and never enter a sitemap.
- players: at least one stored *appearance* (starter or substitute in a
  persisted lineup; ratings only exist for appeared players, so they are
  a subset). Squad-only players get a ``noindex`` page when visited and
  are excluded from the sitemap; unknown players 404. Players known
  only from stored goal events (audit cycle 121) also get a ``noindex``
  page carrying their recorded goals, and stay out of the sitemap.
- teams / leagues: at least one real stored match.

Everything rendered here comes from the local stores (primary match
catalogue + canonical source records persisted by Phases 1–2). Nothing is
inferred: venue is shown only when a stored record carries it (the ESPN
scoreboard/summary persistence does not store one, so it is normally
absent), and no attendance, ticket or offer data is ever emitted.
"""
from __future__ import annotations

import html
import json
import re
import time
import unicodedata
import urllib.parse
from typing import Any

from services.api.providers.identity import normalize_text, team_key
from services.api.textutil import fold_search

FINAL_STATUSES = {'FT', 'AET', 'PEN'}
LIVE_STATUSES = {'1H', '2H', 'HT', 'ET', 'BT', 'P', 'LIVE'}
STATUS_AR = {
    'NS': 'لم تبدأ بعد', 'TBD': 'لم يُحدد', 'FT': 'انتهت', 'AET': 'انتهت بعد وقت إضافي',
    'PEN': 'انتهت بركلات الترجيح', '1H': 'الشوط الأول — مباشر', '2H': 'الشوط الثاني — مباشر',
    'HT': 'استراحة الشوطين — مباشر', 'ET': 'وقت إضافي — مباشر', 'BT': 'استراحة — مباشر',
    'P': 'ركلات ترجيح — مباشر', 'LIVE': 'مباشر', 'POSTP': 'مؤجلة', 'CANC': 'ملغاة',
    'ABD': 'مهجورة', 'SUSP': 'موقوفة', 'INT': 'منقطة',
}
EVENT_AR = {
    'goal': 'هدف', 'penalty_goal': 'هدف من ركلة جزاء', 'own_goal': 'هدف عكسي',
    'yellow_card': 'بطاقة صفراء', 'red_card': 'بطاقة حمراء',
    'substitution': 'تبديل', 'assist': 'تمريرة حاسمة',
}

_GOAL_EVENT_TYPES = frozenset({'goal', 'penalty_goal'})
"""Goal types that count toward a player's goals total — mirrors
player_data.GOAL_TYPES (own goals are tallied separately there)."""

# ---------------------------------------------------------------------------
# Identity / slug helpers
# ---------------------------------------------------------------------------

def slugify(text: Any) -> str:
    """URL slug: casefolded, alphanumerics kept (Unicode-aware), runs of
    anything else collapsed to single dashes."""
    value = str(text or '').strip().casefold()
    value = ''.join(ch if (ch.isalnum() or ch in '-_') else '-' for ch in value)
    return re.sub(r'-{2,}', '-', value).strip('-') or 'x'


def ascii_fold(text: Any) -> str:
    """Strip diacritics to plain ASCII (NFKD + drop combining marks):
    'Süper Lig' -> 'Super Lig', 'Brasileirão Série A' ->
    'Brasileirao Serie A'. Used only to heal ASCII-typed spellings of
    names whose canonical slug keeps the Unicode letters; the canonical
    slug itself is never folded."""
    decomposed = unicodedata.normalize('NFKD', str(text or ''))
    return ''.join(ch for ch in decomposed if not unicodedata.combining(ch)).encode(
        'ascii', 'ignore').decode('ascii')


def team_slug(team_id: Any) -> str:
    value = str(team_id or '')
    return slugify(value[len('team:'):] if value.startswith('team:') else value)


def league_slug(league_id: Any) -> str:
    value = str(league_id or '')
    return slugify(value[len('league:'):] if value.startswith('league:') else value)


# Localized league-name aliases. The web app displays Arabic league names
# (its LEAGUE_NAMES map), and earlier builds generated /league/ URLs from
# the LOCALIZED name, so Arabic slugs like the slugified form of
# 'الدوري السعودي للمحترفين' exist in shared links and browser histories.
# The directory is keyed by the stored (English) name slug; this map heals
# those Arabic URLs by resolving them to the canonical slug instead of a
# 404. Mirrors the client's LEAGUE_NAMES (en, ar) pairs.
_LEAGUE_NAME_PAIRS = (
    ('Premier League', 'الدوري الإنجليزي الممتاز'),
    ('La Liga', 'الدوري الإسباني'),
    ('Serie A', 'الدوري الإيطالي'),
    ('Bundesliga', 'الدوري الألماني'),
    ('Ligue 1', 'الدوري الفرنسي'),
    ('UEFA Champions League', 'دوري أبطال أوروبا'),
    ('MLS', 'الدوري الأمريكي'),
    ('Saudi Pro League', 'الدوري السعودي للمحترفين'),
    ('UEFA Europa League', 'الدوري الأوروبي'),
    ('UEFA Conference League', 'دوري المؤتمر الأوروبي'),
    ('Championship', 'دوري البطولة الإنجليزية'),
    ('Eredivisie', 'الدوري الهولندي'),
    ('Primeira Liga', 'الدوري البرتغالي'),
    ('Süper Lig', 'الدوري التركي'),
    ('Brasileirão Série A', 'الدوري البرازيلي'),
    ('Liga Profesional', 'الدوري الأرجنتيني'),
    ('Liga MX', 'الدوري المكسيكي'),
    ('Copa Libertadores', 'كوبا ليبرتادوريس'),
    ('Scottish Premiership', 'الدوري الاسكتلندي الممتاز'),
    ('Belgian Pro League', 'الدوري البلجيكي'),
    ('FA Cup', 'كأس الاتحاد الإنجليزي'),
    ('Copa del Rey', 'كأس ملك إسبانيا'),
)
LEAGUE_SLUG_ALIASES = {slugify(ar): slugify(en) for en, ar in _LEAGUE_NAME_PAIRS}
# Cycle 156: ASCII-folded spellings heal to the canonical Unicode slug.
# A user typing /league/super-lig — or an external site linking the
# ASCII form — gets the Süper Lig page instead of a 404, and the same
# for /league/brasileirao-serie-a. Only pairs whose fold differs from
# the canonical slug gain an entry, and a folded slug never shadows a
# canonical slug or an existing alias, so the map stays collision-free
# and the sitemap keeps the canonical slug only (no duplicates).
_CANONICAL_LEAGUE_SLUGS = {slugify(en) for en, _ in _LEAGUE_NAME_PAIRS}
for _en, _ar in _LEAGUE_NAME_PAIRS:
    _folded = slugify(ascii_fold(_en))
    _canonical = slugify(_en)
    if (_folded != _canonical and _folded not in _CANONICAL_LEAGUE_SLUGS
            and _folded not in LEAGUE_SLUG_ALIASES):
        LEAGUE_SLUG_ALIASES[_folded] = _canonical


def player_id_for(name: Any, team: Any) -> str:
    """Player identity in this platform is (name, team) — the same key the
    profile API, top-scorers and ratings use."""
    return slugify(name) + '--' + slugify(team)


def is_real_match(match: dict) -> bool:
    """A real stored fixture: not flagged demo and not demo-sourced."""
    return not match.get('demo') and str(match.get('source') or '') != 'demo'


def _date_of(iso: Any) -> str | None:
    value = str(iso or '')[:10]
    return value if re.match(r'^\d{4}-\d{2}-\d{2}$', value) else None


def _updated_date(updated_at: Any) -> str | None:
    try:
        return time.strftime('%Y-%m-%d', time.gmtime(int(updated_at)))
    except (TypeError, ValueError, OverflowError):
        return None


# ---------------------------------------------------------------------------
# Store assembly (single passes over the local stores)
# ---------------------------------------------------------------------------

def load_matches(conn) -> list[dict]:
    """All stored match payloads with their row ``updated_at`` attached."""
    out = []
    for row in conn.execute('SELECT payload, updated_at FROM matches ORDER BY kickoff DESC'):
        try:
            payload = json.loads(row['payload'])
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict):
            payload['_updated_at'] = row['updated_at']
            out.append(payload)
    return out


def build_player_index(store, matches_by_id: dict,
                       extra_events: list[dict] | None = None,
                       lineup_rows: list[dict] | None = None) -> dict:
    """One pass over persisted lineups -> {player_id: identity + counts}.

    ``lineup_rows`` (audit cycle 248): pre-read lineup rows (the
    team_hub_snapshot shape, identical to what source_records
    returns) so build_team_hub can reuse its single-connection
    snapshot instead of opening a second connection here. When it is
    None the store is read as before; ``store`` itself is only
    touched on that path.

    Identity (position/number) follows the most recent stored appearance,
    mirroring ``player_data.build_player_profile``.

    ``extra_events`` (audit cycle 121): rows from the primary events
    table for players known only from stored goal events (OpenLigaDB /
    football-json scorers persisted by save_match). They have no ESPN
    lineup record, so without a slot their SEO page 404s although the
    profile, search and catalog all resolve them. Only missing slots
    are seeded — a lineup player's slot (identity, appearances,
    position) is never touched by its events. A seeded slot keeps
    appearances 0 (a goal is not a recorded lineup appearance), so
    ``player_qualifies`` stays False: the page renders noindex and the
    sitemap keeps excluding the player. Goals are counted from goal
    events and ``lastmod`` follows the event's match kickoff.
    """
    index: dict[str, dict] = {}
    rows = lineup_rows if lineup_rows is not None \
        else store.source_records('espn', 'lineup')
    for row in rows:
        payload = row['payload']
        if not isinstance(payload, dict):
            continue
        team = str(payload.get('team') or '')
        match_id = str(payload.get('fixture_id') or '')
        kickoff = str((matches_by_id.get(match_id) or {}).get('kickoff') or '')
        entries = payload.get('players') or []
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get('name') or '').strip()
            if not name:
                continue
            pid = player_id_for(name, team)
            slot = index.setdefault(pid, {
                'id': pid, 'name': name, 'team': team, 'appearances': 0,
                'starts': 0, 'position': None, 'number': None,
                '_kickoff': '', 'lastmod': None})
            if entry.get('starter') or entry.get('subbed_in'):
                slot['appearances'] += 1
                if entry.get('starter'):
                    slot['starts'] += 1
                day = _date_of(kickoff)
                if day and (slot['lastmod'] is None or day > slot['lastmod']):
                    slot['lastmod'] = day
            if kickoff >= slot['_kickoff']:
                slot['_kickoff'] = kickoff
                slot['position'] = entry.get('position')
                slot['number'] = entry.get('number')
    if extra_events:
        for event in extra_events:
            if not isinstance(event, dict):
                continue
            name = str(event.get('player') or '').strip()
            team = str(event.get('team') or '').strip()
            if not name or not team:
                continue
            pid = player_id_for(name, team)
            slot = index.get(pid)
            if slot is None:
                slot = index[pid] = {
                    'id': pid, 'name': name, 'team': team, 'appearances': 0,
                    'starts': 0, 'position': None, 'number': None,
                    'goals': 0, 'events_only': True,
                    '_kickoff': '', 'lastmod': None}
            elif not slot.get('events_only'):
                # A lineup player's slot is never touched by its events.
                continue
            if str(event.get('type') or '') in _GOAL_EVENT_TYPES:
                slot['goals'] = int(slot.get('goals') or 0) + 1
            match_id = str(event.get('match_id')
                           or event.get('fixture_id') or '')
            day = _date_of(str((matches_by_id.get(match_id) or {})
                               .get('kickoff') or ''))
            if day and (slot['lastmod'] is None or day > slot['lastmod']):
                slot['lastmod'] = day
    for slot in index.values():
        slot.pop('_kickoff', None)
    return index


def player_qualifies(slot: dict) -> bool:
    """Indexable threshold: at least one stored appearance (a rating can
    only exist for an appeared player, so ratings are covered)."""
    return int(slot.get('appearances') or 0) >= 1


def build_team_directory(conn, matches: list[dict]) -> dict:
    """{team_slug: team facts + stored matches + logo} from the catalogue.

    One slot per club, keyed by the canonical ``team_key`` — not by
    the raw display name. Providers disagree on spellings for the
    same club ('Rennes' vs 'Stade Rennais', 'RC Strasbourg' vs
    'RC Strasbourg Alsace' vs 'Strasbourg', 'Inter' vs
    'Internazionale'), and the old slugify(name) keying gave each
    spelling its own slot: split SEO pages and a sitemap listing
    the same club two or three times (audit cycle 159, verified
    live 2026-12-04). The canonical slot is the shortest spelling,
    ties broken alphabetically ('Rennes' over 'Stade Rennais',
    'Strasbourg' over 'RC Strasbourg', 'Inter' over
    'Internazionale'), so the surviving URL is the name fans type.
    Match sides are attributed through the same key, so a club's
    page carries every stored match under every spelling; sides
    for clubs with no teams row fall back to a slugify(name) slot
    (also keyed, so two spellings of an unlisted club still meet).
    """
    directory: dict[str, dict] = {}
    key_to_slug: dict[str, str] = {}
    rows = [dict(r) for r in conn.execute(
        'SELECT id, name, country FROM teams ORDER BY name')]
    by_key: dict[str, list[dict]] = {}
    for row in rows:
        by_key.setdefault(team_key(row['name']), []).append(row)
    for key, group in by_key.items():
        winner = min(group, key=lambda r: (len(normalize_text(r['name']).split()),
                                           r['name']))
        slug = team_slug(winner['id'])
        key_to_slug[key] = slug
        directory[slug] = {
            'id': str(winner['id']), 'slug': slug,
            'name': winner['name'], 'country': winner['country'] or '',
            'logo': None, 'matches': [], 'real_matches': 0, 'lastmod': None,
            'leagues': {}}
    for match in matches:
        for side in ('home', 'away'):
            name = str(match.get(side) or '')
            if not name:
                continue
            key = team_key(name)
            slug = key_to_slug.get(key)
            if slug is None:
                slug = slugify(name)
                key_to_slug[key] = slug
                if slug not in directory:
                    directory[slug] = {
                        'id': 'team:' + slug, 'slug': slug, 'name': name,
                        'country': match.get('country') or '', 'logo': None,
                        'matches': [], 'real_matches': 0, 'lastmod': None,
                        'leagues': {}}
            slot = directory[slug]
            slot['matches'].append(match)
            if is_real_match(match):
                slot['real_matches'] += 1
            logo = match.get(side + '_logo')
            if logo and not slot['logo']:
                slot['logo'] = logo
            day = _updated_date(match.get('_updated_at'))
            if day and (slot['lastmod'] is None or day > slot['lastmod']):
                slot['lastmod'] = day
            lid = str(match.get('league') or '')
            if lid:
                slot['leagues'][league_slug('league:' + slugify(lid))] = lid
    return directory


def canonical_team_slot(teams: dict, name: str) -> dict | None:
    """The directory slot serving a club under any of its spellings.

    Used by serve_team_page's fallback: an alias slug ('stade-rennais')
    has no slot of its own after the cycle-159 unification, so the
    resolved row is remapped to its canonical slot ('rennes') by
    canonical team key instead of 404ing. Returns None when no slot
    shares the name's key.
    """
    key = team_key(name)
    for slot in teams.values():
        if team_key(slot.get('name')) == key:
            return slot
    return None


def build_league_directory(conn, matches: list[dict]) -> dict:
    """{league_slug: league facts + stored matches} from the catalogue."""
    directory: dict[str, dict] = {}
    for row in conn.execute('SELECT id, name, country FROM leagues ORDER BY name'):
        directory[league_slug(row['id'])] = {
            'id': str(row['id']), 'slug': league_slug(row['id']),
            'name': row['name'], 'country': row['country'] or '',
            'espn_slug': None, 'matches': [], 'real_matches': 0, 'lastmod': None}
    for match in matches:
        slug = league_slug('league:' + slugify(match.get('league')))
        slot = directory.get(slug)
        if slot is None:
            continue
        slot['matches'].append(match)
        if is_real_match(match):
            slot['real_matches'] += 1
        if match.get('espn_slug') and not slot['espn_slug']:
            slot['espn_slug'] = match['espn_slug']
        day = _updated_date(match.get('_updated_at'))
        if day and (slot['lastmod'] is None or day > slot['lastmod']):
            slot['lastmod'] = day
    return directory


def compute_table(matches: list[dict]) -> list[dict]:
    """League table computed from stored final results only (the same
    honest fallback /api/stats/standings uses), labelled as such by the
    caller."""
    table: dict[str, dict] = {}
    for match in matches:
        if str(match.get('status')) not in FINAL_STATUSES:
            continue
        hs, as_ = match.get('home_score'), match.get('away_score')
        if hs is None or as_ is None:
            continue
        for side, gf, ga in (('home', hs, as_), ('away', as_, hs)):
            name = str(match.get(side) or '')
            if not name:
                continue
            row = table.setdefault(name, {'team': name, 'played': 0, 'won': 0,
                                          'drawn': 0, 'lost': 0, 'gf': 0,
                                          'ga': 0, 'gd': 0, 'points': 0})
            row['played'] += 1
            row['gf'] += gf
            row['ga'] += ga
            if gf > ga:
                row['won'] += 1
                row['points'] += 3
            elif gf == ga:
                row['drawn'] += 1
                row['points'] += 1
            else:
                row['lost'] += 1
    rows = list(table.values())
    for row in rows:
        row['gd'] = row['gf'] - row['ga']
    rows.sort(key=lambda x: (-x['points'], -x['gd'], -x['gf'], x['team'].casefold()))
    return rows


# ---------------------------------------------------------------------------
# Sitemap assembly
# ---------------------------------------------------------------------------

def collect_sitemap_groups(conn, store, legacy: dict) -> dict:
    """Build the five sitemap children from stored data.

    ``legacy`` carries the Iteration-50 shell entries for the main child:
    {'league_ids': [...], 'team_ids': [...], 'match_rows': [{id, updated_at}]}.
    Returns {kind: [(path, lastmod, changefreq, priority), ...]} plus a
    'stats' block with the threshold accounting used by the gate report.
    """
    matches = load_matches(conn)
    teams = build_team_directory(conn, matches)
    leagues = build_league_directory(conn, matches)
    matches_by_id = {str(m.get('id')): m for m in matches}
    # Audit cycle 121: the player index also seeds slots for scorers
    # known only from stored goal events, so the sitemap's thin-player
    # accounting stays honest (they are still excluded — appearances
    # 0 never qualifies — but counted, not silently missing). The
    # guard keeps bare test connections without an events table safe.
    try:
        event_rows = [dict(r) for r in conn.execute(
            "SELECT match_id, minute, type, team, player FROM events "
            "WHERE player IS NOT NULL AND trim(player)<>''")]
    except Exception:
        event_rows = []
    players = build_player_index(store, matches_by_id,
                                 extra_events=event_rows)

    main = [('/', None, 'daily', '1.0')]
    for anchor, freq, prio in (('#matches', 'hourly', '0.9'), ('#leagues', 'weekly', '0.8'),
                               ('#news', 'daily', '0.8'), ('#calendar', 'daily', '0.7'),
                               ('#directory', 'weekly', '0.7'), ('#predictions', 'weekly', '0.6'),
                               ('#scouting', 'weekly', '0.6'), ('#community', 'daily', '0.6'),
                               ('#about', 'monthly', '0.4')):
        main.append(('/' + anchor, None, freq, prio))
    for lid in legacy.get('league_ids') or []:
        main.append(('/?league=' + urllib.parse.quote(str(lid), safe=''), None, 'weekly', '0.7'))
    for tid in legacy.get('team_ids') or []:
        main.append(('/?team=' + urllib.parse.quote(str(tid), safe=''), None, 'weekly', '0.5'))
    for row in legacy.get('match_rows') or []:
        main.append(('/?match=' + urllib.parse.quote(str(row['id']), safe=''),
                     _updated_date(row.get('updated_at')), 'daily', '0.6'))

    match_entries, demo_matches = [], 0
    for match in matches:
        if not is_real_match(match):
            demo_matches += 1
            continue
        status = str(match.get('status') or '')
        freq, prio = (('monthly', '0.5') if status in FINAL_STATUSES
                      else ('hourly', '0.7') if status in LIVE_STATUSES
                      else ('daily', '0.6'))
        match_entries.append(('/match/' + urllib.parse.quote(str(match['id']), safe=''),
                              _updated_date(match.get('_updated_at')), freq, prio))

    team_entries, thin_teams = [], 0
    for slug, slot in sorted(teams.items()):
        if slot['real_matches'] < 1:
            thin_teams += 1
            continue
        team_entries.append(('/team/' + urllib.parse.quote(slug, safe=''),
                             slot['lastmod'], 'weekly', '0.6'))

    league_entries, thin_leagues = [], 0
    for slug, slot in sorted(leagues.items()):
        if slot['real_matches'] < 1:
            thin_leagues += 1
            continue
        league_entries.append(('/league/' + urllib.parse.quote(slug, safe=''),
                               slot['lastmod'], 'daily', '0.8'))

    player_entries, thin_players = [], 0
    for pid, slot in sorted(players.items()):
        if not player_qualifies(slot):
            thin_players += 1
            continue
        player_entries.append(('/player/' + urllib.parse.quote(pid, safe=''),
                               slot['lastmod'], 'monthly', '0.4'))

    # Phase 10: published newsroom reports join the main child. Drafts and
    # archived reports are never indexed. The table exists on every
    # initialised store; the guard keeps bare test connections safe.
    report_entries = []
    try:
        for row in conn.execute("SELECT id, published_at, updated_at FROM editorial_reports "
                                "WHERE status='published' ORDER BY published_at DESC"):
            stamp = row['published_at'] or row['updated_at']
            report_entries.append(('/report/' + urllib.parse.quote(str(row['id']), safe=''),
                                   _updated_date(stamp), 'weekly', '0.6'))
    except Exception:
        report_entries = []
    main.extend(report_entries)

    return {
        'main': main, 'matches': match_entries, 'teams': team_entries,
        'players': player_entries, 'leagues': league_entries,
        'stats': {'matches_real': len(match_entries), 'matches_demo_excluded': demo_matches,
                  'teams': len(team_entries), 'teams_excluded': thin_teams,
                  'leagues': len(league_entries), 'leagues_excluded': thin_leagues,
                  'players': len(player_entries), 'players_excluded': thin_players,
                  'reports': len(report_entries)},
    }


def render_urlset(base: str, entries: list) -> str:
    from xml.sax.saxutils import escape as xml_escape
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, lastmod, freq, prio in entries:
        loc = xml_escape((base + path) if base else path)
        parts.append('<url><loc>' + loc + '</loc>' +
                     (('<lastmod>' + lastmod + '</lastmod>') if lastmod else '') +
                     '<changefreq>' + freq + '</changefreq><priority>' + prio + '</priority></url>')
    parts.append('</urlset>')
    return '\n'.join(parts) + '\n'


def render_sitemap_index(base: str, groups: dict) -> str:
    from xml.sax.saxutils import escape as xml_escape
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for kind in ('main', 'matches', 'teams', 'players', 'leagues'):
        entries = groups.get(kind) or []
        lastmods = [e[1] for e in entries if e[1]]
        loc = xml_escape((base + '/sitemap-' + kind + '.xml') if base else '/sitemap-' + kind + '.xml')
        parts.append('<sitemap><loc>' + loc + '</loc>' +
                     (('<lastmod>' + max(lastmods) + '</lastmod>') if lastmods else '') +
                     '</sitemap>')
    parts.append('</sitemapindex>')
    return '\n'.join(parts) + '\n'


# ---------------------------------------------------------------------------
# HTML rendering
# ---------------------------------------------------------------------------

def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ''), quote=True)


def _jsonld_script(data: dict) -> str:
    raw = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    return '<script type="application/ld+json">' + raw + '</script>'


def _document(*, title: str, description: str, canonical: str, body: str,
              jsonld: list | None = None, image: str | None = None,
              noindex: bool = False, og_type: str = 'website') -> str:
    head = ['<!DOCTYPE html>', '<html lang="ar" dir="rtl">', '<head>',
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<title>' + _esc(title) + '</title>',
            '<meta name="description" content="' + _esc(description) + '">']
    if noindex:
        head.append('<meta name="robots" content="noindex,follow">')
    if canonical:
        head.append('<link rel="canonical" href="' + _esc(canonical) + '">')
    head.append('<meta property="og:type" content="' + _esc(og_type) + '">')
    head.append('<meta property="og:site_name" content="KOOORA PRO">')
    head.append('<meta property="og:title" content="' + _esc(title) + '">')
    head.append('<meta property="og:description" content="' + _esc(description) + '">')
    if canonical:
        head.append('<meta property="og:url" content="' + _esc(canonical) + '">')
    if image:
        head.append('<meta property="og:image" content="' + _esc(image) + '">')
    head.append('<meta name="twitter:card" content="summary">')
    for node in jsonld or []:
        head.append(_jsonld_script(node))
    head.append('<style>'
                'body{font-family:system-ui,"Segoe UI",Tahoma,sans-serif;background:#050d18;color:#e8f1f2;margin:0;padding:24px 16px 48px;line-height:1.7}'
                'main{max-width:860px;margin:0 auto}h1{font-size:1.7rem;margin:.2em 0}h2{font-size:1.15rem;margin-top:1.6em;color:#2ee6a8}'
                'a{color:#2ee6a8}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #1d2f45;padding:6px 8px;text-align:right}'
                '.meta{color:#9db4c6}.card{background:#0a1626;border:1px solid #1d2f45;border-radius:12px;padding:14px 16px;margin:12px 0}'
                '.score{font-size:1.5rem;font-weight:700}.logo{height:34px;vertical-align:middle}'
                '.demo{background:#5a1d1d;border:1px solid #ff5252;color:#ffd7d7;border-radius:8px;padding:8px 12px}'
                '.app{display:inline-block;background:#2ee6a8;color:#04241a;font-weight:700;border-radius:8px;padding:8px 14px;text-decoration:none}'
                '.skip-link{position:absolute;right:-9999px;top:0;background:#2ee6a8;color:#04241a;font-weight:700;padding:10px 16px;border-radius:0 0 10px 0;z-index:10}'
                '.skip-link:focus{right:0}'
                'footer{margin-top:2.5em;color:#9db4c6;font-size:.85rem}</style>')
    head.append('</head>')
    return '\n'.join(head) + '\n<body><a class="skip-link" href="#main">تخطَّ إلى المحتوى الرئيسي</a><main id="main">' + body + \
        '<footer><a href="/">KOOORA PRO — كووورة برو</a> · صفحات معلومات مولّدة من بيانات المنصة المخزّنة.</footer>' + \
        '</main></body></html>\n'


def _team_ref(base: str, name: str) -> dict:
    ref = {'@type': 'SportsTeam', 'name': name}
    url = (base + '/team/' + slugify(name)) if base else '/team/' + slugify(name)
    ref['url'] = url
    return ref


# Search Console asks SportsEvent pages for two more fields that are
# deliberately NOT emitted: "offers" (the platform sells no tickets —
# inventing one would be fabricated data) and "endDate" (no source
# records a real full-time timestamp; kickoff + 90' would be a guess).
DEFAULT_EVENT_IMAGE = '/icons/icon-512.png'


def match_description(match: dict) -> str:
    """Fact-based one-liner built only from the stored record itself —
    the same sentence render_match_page uses as its meta description:
    teams, league, status, score and date."""
    home, away = str(match.get('home') or ''), str(match.get('away') or '')
    league = str(match.get('league') or '')
    status_label = STATUS_AR.get(str(match.get('status') or ''), str(match.get('status') or ''))
    hs, as_ = match.get('home_score'), match.get('away_score')
    score_txt = (str(hs) + ' - ' + str(as_)) if hs is not None and as_ is not None else 'لم تُسجَّل نتيجة بعد'
    return (home + ' ضد ' + away + ' في ' + league + ' — ' + status_label +
            '، النتيجة: ' + score_txt + '، بتاريخ ' + (_date_of(match.get('kickoff')) or '') +
            '. أحداث المباراة والتشكيلات والتقييمات من بيانات KOOORA PRO المخزّنة.')


def _location_node(match: dict) -> dict | None:
    """Place node from the match's own venue data. The venue may be a
    plain name, or a dict (ESPN summaries carry {name, city, country});
    the location text may ride inside the dict ('location' /
    'venue_location' / city+country) or as a sibling 'venue_location'
    field on the match (canonical home-stadium enrichment)."""
    venue = match.get('venue')
    name = None
    location = None
    if isinstance(venue, dict):
        if venue.get('name'):
            name = str(venue['name'])
        location = venue.get('location') or venue.get('venue_location')
        if not location:
            parts = [str(venue[k]) for k in ('city', 'country') if venue.get(k)]
            location = ', '.join(parts) or None
    elif isinstance(venue, str) and venue.strip():
        name = venue.strip()
    if not location:
        location = match.get('venue_location')
    if not name:
        return None
    if location:
        # Riyadh anomaly (audit list): the source put the stadium
        # name in the city slot, so address repeated the venue
        # ("King Fahd International Stadium, Saudi Arabia" as the
        # address of King Fahd International Stadium). Drop a
        # leading segment that merely repeats the venue name; keep
        # the honest remainder, invent nothing.
        segments = [s.strip() for s in str(location).split(',') if s.strip()]
        if segments and fold_search(segments[0]) == fold_search(name):
            segments = segments[1:]
        location = ', '.join(segments) or None
    node = {'@type': 'Place', 'name': name}
    if location and str(location).strip():
        node['address'] = str(location).strip()
    return node


def match_jsonld(match: dict, base: str) -> dict:
    home = str(match.get('home') or '')
    away = str(match.get('away') or '')
    status = str(match.get('status') or '')
    event_status = ('https://schema.org/EventCompleted' if status in FINAL_STATUSES
                    else 'https://schema.org/EventInProgress' if status in LIVE_STATUSES
                    else 'https://schema.org/EventScheduled')
    home_ref, away_ref = _team_ref(base, home), _team_ref(base, away)
    node = {'@context': 'https://schema.org', '@type': 'SportsEvent',
            'name': home + ' ضد ' + away if home and away else (home or away),
            'sport': 'Soccer', 'eventStatus': event_status,
            'description': match_description(match),
            'homeTeam': home_ref, 'awayTeam': away_ref,
            'competitor': [home_ref, away_ref],
            'performer': [home_ref, away_ref]}
    if match.get('kickoff'):
        node['startDate'] = str(match['kickoff'])
    location = _location_node(match)
    if location:
        node['location'] = location
    images = [str(match[k]) for k in ('home_logo', 'away_logo') if match.get(k)]
    node['image'] = images or [(base + DEFAULT_EVENT_IMAGE) if base else DEFAULT_EVENT_IMAGE]
    return node


def _match_link(base: str, match: dict) -> str:
    return (base + '/match/' + urllib.parse.quote(str(match.get('id')), safe=''))


def _match_row(base: str, match: dict) -> str:
    hs, as_ = match.get('home_score'), match.get('away_score')
    score = (str(hs) + ' - ' + str(as_)) if hs is not None and as_ is not None else 'ضد'
    label = STATUS_AR.get(str(match.get('status') or ''), str(match.get('status') or ''))
    return ('<div class="card"><a href="' + _esc(_match_link(base, match)) + '"><b>' +
            _esc(match.get('home')) + '</b> ' + score + ' <b>' + _esc(match.get('away')) +
            '</b></a><br><span class="meta">' + _esc(match.get('league')) + ' · ' +
            _esc(_date_of(match.get('kickoff')) or '') + ' · ' + _esc(label) + '</span></div>')


def render_match_page(base: str, match: dict, events: list, lineups: list,
                      statistics: list, ratings: list, player_index: dict) -> tuple[str, bool]:
    """Returns (html, noindex). Demo fixtures render labelled + noindex."""
    demo = not is_real_match(match)
    home, away = str(match.get('home') or ''), str(match.get('away') or '')
    league = str(match.get('league') or '')
    league_path = '/league/' + league_slug('league:' + slugify(league))
    status_label = STATUS_AR.get(str(match.get('status') or ''), str(match.get('status') or ''))
    hs, as_ = match.get('home_score'), match.get('away_score')
    score_txt = (str(hs) + ' - ' + str(as_)) if hs is not None and as_ is not None else 'لم تُسجَّل نتيجة بعد'
    title = home + ' ضد ' + away + ' — ' + league + ' | KOOORA PRO'
    description = match_description(match)
    body = []
    if demo:
        body.append('<p class="demo">بيانات تجريبية (DEMO) — هذه المباراة جزء من بيانات العرض التوضيحي وليست مباراة حقيقية.</p>')
    logos = ''
    if match.get('home_logo'):
        logos += '<img class="logo" src="' + _esc(match['home_logo']) + '" alt=""> '
    if match.get('away_logo'):
        logos += '<img class="logo" src="' + _esc(match['away_logo']) + '" alt=""> '
    body.append('<h1>' + logos + _esc(home) + ' ضد ' + _esc(away) + '</h1>')
    body.append('<p class="meta"><a href="' + _esc((base + league_path) if base else league_path) + '">' +
                _esc(league) + '</a> · ' + _esc(match.get('kickoff') or '') + ' · ' + _esc(status_label) + '</p>')
    body.append('<p class="score">' + _esc(score_txt) + '</p>')
    body.append('<p><a class="app" href="/?match=' + _esc(urllib.parse.quote(str(match.get('id')), safe='')) +
                '">افتح في التطبيق</a> · <a href="/team/' + _esc(slugify(home)) + '">صفحة ' + _esc(home) +
                '</a> · <a href="/team/' + _esc(slugify(away)) + '">صفحة ' + _esc(away) + '</a></p>')
    if events:
        body.append('<h2>أحداث المباراة</h2>')
        rows = []
        for event in events:
            kind = EVENT_AR.get(str(event.get('type') or ''), str(event.get('type') or ''))
            player = str(event.get('player') or '')
            team = str(event.get('team') or '')
            player_html = _esc(player)
            if player and (player_id_for(player, team) in player_index) and \
                    player_qualifies(player_index[player_id_for(player, team)]):
                player_html = ('<a href="/player/' + _esc(player_id_for(player, team)) + '">' +
                               _esc(player) + '</a>')
            minute = event.get('minute')
            rows.append('<tr><td>' + (str(minute) + '′' if minute is not None else '—') +
                        '</td><td>' + _esc(kind) + '</td><td>' + player_html +
                        '</td><td>' + _esc(team) + '</td></tr>')
        body.append('<table>' + ''.join(rows) + '</table>')
    if lineups:
        body.append('<h2>التشكيلات</h2>')
        for lineup in lineups:
            if not isinstance(lineup, dict):
                continue
            team = str(lineup.get('team') or '')
            entries = lineup.get('players') or []
            starters = [p for p in entries if isinstance(p, dict)
                        and p.get('starter')] if isinstance(entries, list) else []
            names = []
            for entry in starters:
                name = str(entry.get('name') or '')
                pid = player_id_for(name, team)
                if pid in player_index and player_qualifies(player_index[pid]):
                    names.append('<a href="/player/' + _esc(pid) + '">' + _esc(name) + '</a>')
                else:
                    names.append(_esc(name))
            body.append('<div class="card"><b>' + _esc(team) + '</b> · التشكيل: ' +
                        _esc(lineup.get('formation') or 'غير مُدخَل') + '<br>' +
                        ' · '.join(names) + '</div>')
    if statistics:
        body.append('<h2>إحصائيات الفريقين</h2>')
        by_team = {str(s.get('team') or ''): {str(x.get('type') or x.get('name')): x.get('value')
                                              for x in (s.get('statistics') or [])}
                   for s in statistics}
        keys = []
        for stats in by_team.values():
            for key in stats:
                if key not in keys:
                    keys.append(key)
        rows = ['<tr><th>الإحصائية</th><th>' + _esc(home) + '</th><th>' + _esc(away) + '</th></tr>']
        for key in keys[:20]:
            rows.append('<tr><td>' + _esc(key) + '</td><td>' + _esc(by_team.get(home, {}).get(key, '—')) +
                        '</td><td>' + _esc(by_team.get(away, {}).get(key, '—')) + '</td></tr>')
        body.append('<table>' + ''.join(rows) + '</table>')
    if ratings:
        body.append('<h2>أعلى تقييمات اللاعبين (نموذج KOOORA PRO v1.0)</h2>')
        rows = []
        for entry in ratings[:6]:
            pid = player_id_for(entry.get('player'), entry.get('team'))
            name_html = ('<a href="/player/' + _esc(pid) + '">' + _esc(entry.get('player')) + '</a>'
                         if pid in player_index and player_qualifies(player_index[pid])
                         else _esc(entry.get('player')))
            rows.append('<tr><td>' + name_html + '</td><td>' + _esc(entry.get('team')) +
                        '</td><td><b>' + _esc(entry.get('rating')) + '</b></td></tr>')
        body.append('<table>' + ''.join(rows) + '</table>')
    canonical = (base + '/match/' + urllib.parse.quote(str(match.get('id')), safe='')) if base else ''
    return _document(title=title, description=description, canonical=canonical,
                     image=match.get('home_logo'), jsonld=[match_jsonld(match, base)],
                     body='\n'.join(body), noindex=demo), demo


def render_team_page(base: str, team: dict, player_index: dict) -> tuple[str, bool]:
    name = team['name']
    noindex = team['real_matches'] < 1
    matches = sorted(team['matches'], key=lambda m: str(m.get('kickoff') or ''), reverse=True)
    upcoming = [m for m in matches if str(m.get('status')) not in FINAL_STATUSES]
    upcoming.sort(key=lambda m: str(m.get('kickoff') or ''))
    recent = [m for m in matches if str(m.get('status')) in FINAL_STATUSES]
    title = name + ' — مباريات ونتائج وتشكيلة | KOOORA PRO'
    description = ('صفحة فريق ' + name + ': آخر النتائج والمباريات القادمة والتشكيلة من بيانات KOOORA PRO المخزّنة (' +
                   str(len(matches)) + ' مباراة مخزّنة).')
    jsonld = {'@context': 'https://schema.org', '@type': 'SportsTeam', 'name': name,
              'sport': 'Soccer', 'url': (base + '/team/' + team['slug']) if base else '/team/' + team['slug']}
    if team.get('logo'):
        jsonld['logo'] = team['logo']
    league_names = list(team['leagues'].values())
    if len(league_names) == 1:
        jsonld['memberOf'] = {'@type': 'SportsLeague', 'name': league_names[0],
                              'url': (base + '/league/' + league_slug('league:' + slugify(league_names[0]))) if base else '/league/' + league_slug('league:' + slugify(league_names[0]))}
    body = []
    if noindex:
        body.append('<p class="demo">لا توجد مباريات حقيقية مخزّنة لهذا الفريق بعد — الصفحة غير مفهرسة.</p>')
    body.append('<h1>' + ('<img class="logo" src="' + _esc(team['logo']) + '" alt=""> ' if team.get('logo') else '') + _esc(name) + '</h1>')
    if team.get('country'):
        body.append('<p class="meta">' + _esc(team['country']) + '</p>')
    if league_names:
        links = ' · '.join('<a href="/league/' + _esc(league_slug('league:' + slugify(n))) + '">' + _esc(n) + '</a>' for n in league_names)
        body.append('<p>البطولات: ' + links + '</p>')
    body.append('<p><a class="app" href="/?team=' + _esc(urllib.parse.quote(team['id'], safe='')) + '">افتح في التطبيق</a></p>')
    if recent:
        body.append('<h2>آخر النتائج</h2>' + ''.join(_match_row(base, m) for m in recent[:10]))
    if upcoming:
        body.append('<h2>المباريات القادمة</h2>' + ''.join(_match_row(base, m) for m in upcoming[:10]))
    # Squad spans every spelling of this club: lineup records carry
    # the team name their source used ('Stade Rennais' in ESPN
    # lineups, 'Rennes' in the archive), so the filter is by
    # canonical team key, not exact name (audit cycle 159 — the
    # exact-name filter hid the live half's players from the
    # archive half's page).
    squad = [s for s in player_index.values()
             if team_key(s.get('team')) == team_key(name)]
    squad.sort(key=lambda s: (-s['appearances'], s['name'].casefold()))
    if squad:
        # Audit cycle 121: events-only scorers join the squad list —
        # they have no recorded lineup appearance, so their row shows
        # the recorded goals instead of a bare "0 مشاركة".
        header = ('التشكيلة (من التشكيلات والأحداث المخزّنة)'
                  if any(s.get('events_only') for s in squad)
                  else 'التشكيلة (من التشكيلات المخزّنة)')
        body.append('<h2>' + header + '</h2><table>')
        for slot in squad[:40]:
            label = _esc(slot['name']) + (' · ' + _esc(slot['position']) if slot.get('position') else '')
            cell = ('<a href="/player/' + _esc(slot['id']) + '">' + label + '</a>'
                    if player_qualifies(slot) else label)
            stats = str(slot['appearances']) + ' مشاركة'
            if slot.get('events_only') and slot.get('goals'):
                stats += ' · ' + str(slot['goals']) + ' أهداف'
            body.append('<tr><td>' + cell + '</td><td>' + stats + '</td></tr>')
        body.append('</table>')
    canonical = (base + '/team/' + team['slug']) if base else ''
    return _document(title=title, description=description, canonical=canonical,
                     image=team.get('logo'), jsonld=[jsonld], body='\n'.join(body),
                     noindex=noindex), noindex


def render_league_page(base: str, league: dict, table_rows: list, table_source: str,
                       scorers: list, player_index: dict) -> tuple[str, bool]:
    name = league['name']
    noindex = league['real_matches'] < 1
    matches = sorted(league['matches'], key=lambda m: str(m.get('kickoff') or ''), reverse=True)
    title = name + ' — جدول الترتيب والمباريات | KOOORA PRO'
    description = ('بطولة ' + name + ': جدول الترتيب والمباريات والنتائج والهدّافون من بيانات KOOORA PRO المخزّنة (' +
                   str(len(matches)) + ' مباراة مخزّنة).')
    jsonld = {'@context': 'https://schema.org', '@type': 'SportsLeague', 'name': name,
              'sport': 'Soccer', 'url': (base + '/league/' + league['slug']) if base else '/league/' + league['slug']}
    body = []
    if noindex:
        body.append('<p class="demo">لا توجد مباريات حقيقية مخزّنة لهذه البطولة بعد — الصفحة غير مفهرسة.</p>')
    body.append('<h1>' + _esc(name) + '</h1>')
    if league.get('country'):
        body.append('<p class="meta">' + _esc(league['country']) + '</p>')
    body.append('<p><a class="app" href="/?league=' + _esc(urllib.parse.quote(league['id'], safe='')) + '">افتح في التطبيق</a></p>')
    if table_rows:
        body.append('<h2>جدول الترتيب</h2><p class="meta">' + _esc(table_source) + '</p><table>')
        body.append('<tr><th>#</th><th>الفريق</th><th>لعب</th><th>فاز</th><th>تعادل</th><th>خسر</th><th>له</th><th>عليه</th><th>الفارق</th><th>نقاط</th></tr>')
        for i, row in enumerate(table_rows, 1):
            body.append('<tr><td>' + str(i) + '</td><td><a href="/team/' + _esc(slugify(row['team'])) + '">' +
                        _esc(row['team']) + '</a></td><td>' + str(row['played']) + '</td><td>' + str(row['won']) +
                        '</td><td>' + str(row['drawn']) + '</td><td>' + str(row['lost']) + '</td><td>' + str(row['gf']) +
                        '</td><td>' + str(row['ga']) + '</td><td>' + str(row['gd']) + '</td><td><b>' + str(row['points']) +
                        '</b></td></tr>')
        body.append('</table>')
    if scorers:
        body.append('<h2>الهدّافون (من الأحداث المخزّنة)</h2><table>')
        for row in scorers:
            pid = player_id_for(row['player'], row.get('team'))
            name_html = ('<a href="/player/' + _esc(pid) + '">' + _esc(row['player']) + '</a>'
                         if pid in player_index and player_qualifies(player_index[pid])
                         else _esc(row['player']))
            body.append('<tr><td>' + name_html + '</td><td>' + _esc(row.get('team')) +
                        '</td><td><b>' + str(row['goals']) + '</b></td></tr>')
        body.append('</table>')
    if matches:
        body.append('<h2>المباريات</h2>' + ''.join(_match_row(base, m) for m in matches[:30]))
    canonical = (base + '/league/' + league['slug']) if base else ''
    return _document(title=title, description=description, canonical=canonical,
                     jsonld=[jsonld], body='\n'.join(body), noindex=noindex), noindex


def render_player_page(base: str, profile: dict, slot: dict) -> tuple[str, bool]:
    """``profile`` is player_data.build_player_profile output (enriched with
    per-history ratings by the caller, like /api/players/profile)."""
    noindex = not player_qualifies(slot)
    name = str(profile.get('player') or slot['name'])
    team = str(profile.get('team') or slot['team'])
    totals = profile.get('totals') or {}
    title = name + ' — ' + team + ' | إحصائيات وتقييمات KOOORA PRO'
    description = (name + ' لاعب ' + team + ': ' + str(totals.get('appearances', 0)) +
                   ' مشاركة، ' + str(totals.get('goals', 0)) + ' أهداف، ' + str(totals.get('assists', 0)) +
                   ' تمريرات حاسمة' + (('، متوسط التقييم ' + str(totals['average_rating'])) if totals.get('average_rating') else '') +
                   ' — من بيانات KOOORA PRO المخزّنة.')
    jsonld = {'@context': 'https://schema.org', '@type': 'Person', 'name': name,
              'url': (base + '/player/' + slot['id']) if base else '/player/' + slot['id'],
              'memberOf': {'@type': 'SportsTeam', 'name': team,
                           'url': (base + '/team/' + slugify(team)) if base else '/team/' + slugify(team)}}
    body = []
    if noindex:
        # Audit cycle 121: an events-only scorer is not a squad player
        # who never appeared — he is known from stored goal events
        # with no lineup record at all, so the thin-page note must say
        # so (and name stored events, not goals, when he scored none).
        if slot.get('events_only'):
            known = ('أهداف مخزّنة' if slot.get('goals')
                     else 'أحداث مخزّنة')
            body.append('<p class="demo">هذا اللاعب معروف من ' + known +
                        ' فقط (لا تشكيلة مسجلة له بعد) — الصفحة غير مفهرسة.</p>')
        else:
            body.append('<p class="demo">هذا اللاعب ضمن تشكيلات مخزّنة لكنه لم يشارك في أي مباراة بعد — الصفحة غير مفهرسة.</p>')
    body.append('<h1>' + _esc(name) + ((' #' + _esc(profile.get('number'))) if profile.get('number') else '') + '</h1>')
    body.append('<p class="meta"><a href="/team/' + _esc(slugify(team)) + '">' + _esc(team) + '</a>' +
                ((' · المركز: ' + _esc(profile.get('position'))) if profile.get('position') else '') + '</p>')
    body.append('<p><a class="app" href="/?player=' + _esc(urllib.parse.quote(name, safe='')) + '">افتح في التطبيق</a></p>')
    body.append('<div class="card"><b>' + str(totals.get('appearances', 0)) + '</b> مشاركة · <b>' +
                str(totals.get('starts', 0)) + '</b> أساسي · <b>' + str(totals.get('goals', 0)) +
                '</b> أهداف · <b>' + str(totals.get('assists', 0)) + '</b> تمريرات حاسمة · <b>' +
                str(totals.get('yellow_cards', 0)) + '</b> بطاقات صفراء · <b>' + str(totals.get('red_cards', 0)) +
                '</b> بطاقات حمراء' +
                ((' · متوسط التقييم <b>' + str(totals['average_rating']) + '</b> (نموذج KOOORA PRO v1.0)') if totals.get('average_rating') else '') + '</div>')
    history = [h for h in (profile.get('history') or []) if h.get('played')]
    if history:
        body.append('<h2>المشاركات</h2>')
        for item in history[:25]:
            hs, as_ = item.get('home_score'), item.get('away_score')
            score = (str(hs) + ' - ' + str(as_)) if hs is not None and as_ is not None else ''
            events_txt = ' · '.join(EVENT_AR.get(str(e.get('type') or ''), str(e.get('type') or '')) +
                                     ((' ' + str(e['minute']) + '′') if e.get('minute') is not None else '')
                                     for e in (item.get('events') or []))
            rating_txt = (' · التقييم <b>' + str(item['rating']) + '</b>') if item.get('rating') else ''
            body.append('<div class="card"><a href="/match/' + _esc(urllib.parse.quote(str(item.get('match_id')), safe='')) +
                        '"><b>' + _esc(item.get('home')) + '</b> ' + score + ' <b>' + _esc(item.get('away')) +
                        '</b></a><br><span class="meta">' + _esc(item.get('league')) + ' · ' +
                        _esc(_date_of(item.get('kickoff')) or '') + ' · ' +
                        ('أساسي' if item.get('role') == 'starter' else 'بديل') + rating_txt +
                        ((' · ' + _esc(events_txt)) if events_txt else '') + '</span></div>')
    if not history:
        # Audit cycle 121: an events-only scorer has no played history
        # to list, so the page would be a bare totals card — list the
        # recorded goals themselves (match + minute), each labelled by
        # its real event type. Lineup players already show their goals
        # inside the appearances cards above, so this stays exclusive
        # to the no-appearances case.
        goal_cards = []
        for item in (profile.get('history') or []):
            for event in (item.get('events') or []):
                kind = str(event.get('type') or '')
                if kind not in _GOAL_EVENT_TYPES and kind != 'own_goal':
                    continue
                hs, as_ = item.get('home_score'), item.get('away_score')
                score = (str(hs) + ' - ' + str(as_)) if hs is not None and as_ is not None else ''
                minute = event.get('minute')
                goal_cards.append(
                    '<div class="card"><a href="/match/' +
                    _esc(urllib.parse.quote(str(item.get('match_id')), safe='')) +
                    '"><b>' + _esc(item.get('home')) + '</b> ' + score + ' <b>' +
                    _esc(item.get('away')) + '</b></a><br><span class="meta">' +
                    _esc(item.get('league')) + ' · ' +
                    _esc(_date_of(item.get('kickoff')) or '') + ' · ' +
                    _esc(EVENT_AR.get(kind, kind)) +
                    ((' ' + str(minute) + '′') if minute is not None else '') +
                    '</span></div>')
        if goal_cards:
            body.append('<h2>الأهداف</h2>' + ''.join(goal_cards[:25]))
    if profile.get('unavailable'):
        body.append('<p class="meta">بيانات غير متاحة من هذا المصدر: ' +
                    _esc('؛ '.join(str(x) for x in profile['unavailable'])) + '</p>')
    canonical = (base + '/player/' + slot['id']) if base else ''
    return _document(title=title, description=description, canonical=canonical,
                     jsonld=[jsonld], body='\n'.join(body), noindex=noindex), noindex


def article_jsonld(report: dict, match: dict | None, base: str) -> dict:
    """NewsArticle structured data for a published Phase 10 report —
    real fields only: headline, dates, author/publisher (the platform
    itself) and the match it reports on as a SportsEvent."""
    url = (base + '/report/' + urllib.parse.quote(str(report.get('id')), safe='')) if base else ''
    node = {'@context': 'https://schema.org', '@type': 'NewsArticle',
            'headline': str(report.get('headline') or ''),
            'inLanguage': 'ar',
            'author': {'@type': 'Organization', 'name': 'KOOORA PRO'},
            'publisher': {'@type': 'Organization', 'name': 'KOOORA PRO'}}
    if url:
        node['mainEntityOfPage'] = url
        node['url'] = url
    published = report.get('published_at')
    if published:
        node['datePublished'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(int(published)))
    updated = report.get('updated_at')
    if updated:
        node['dateModified'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(int(updated)))
    if match:
        node['about'] = match_jsonld(match, base)
    return node


def render_report_page(base: str, report: dict, match: dict | None) -> tuple[str, bool]:
    """A published newsroom report as an indexable article page.
    Returns (html, noindex) — noindex is always False for published
    reports; drafts/archived never reach this renderer (the handler
    404s them like unknown ids)."""
    headline = str(report.get('headline') or '')
    body_text = str(report.get('body') or '')
    league = str(report.get('league') or '')
    first_para = body_text.split('\n\n')[0] if body_text else ''
    description = (first_para[:220] + ('…' if len(first_para) > 220 else '')) or headline
    published = report.get('published_at')
    published_txt = ''
    if published:
        published_txt = time.strftime('%Y-%m-%d', time.gmtime(int(published)))
    body = ['<p class="meta">تقرير KOOORA PRO' +
            ((' · ' + _esc(league)) if league else '') +
            ((' · نُشر ' + _esc(published_txt)) if published_txt else '') + '</p>',
            '<h1>' + _esc(headline) + '</h1>']
    for para in body_text.split('\n\n'):
        lines = [line for line in para.split('\n') if line.strip()]
        if not lines:
            continue
        body.append('<p>' + '<br>'.join(_esc(line) for line in lines) + '</p>')
    if match:
        body.append('<p><a class="app" href="/?match=' +
                    _esc(urllib.parse.quote(str(match.get('id')), safe='')) +
                    '">افتح المباراة في التطبيق</a> · <a href="/match/' +
                    _esc(urllib.parse.quote(str(match.get('id')), safe='')) +
                    '">صفحة المباراة</a></p>')
    canonical = (base + '/report/' + urllib.parse.quote(str(report.get('id')), safe='')) if base else ''
    return _document(title=headline + ' | KOOORA PRO', description=description,
                     canonical=canonical, og_type='article',
                     jsonld=[article_jsonld(report, match, base)],
                     body='\n'.join(body), noindex=False), False


def render_not_found(base: str, label: str) -> str:
    return _document(title='غير موجود | KOOORA PRO',
                     description='الصفحة المطلوبة غير موجودة في بيانات KOOORA PRO المخزّنة.',
                     canonical='', body='<h1>غير موجود</h1><p>لا توجد صفحة ' + _esc(label) +
                     ' مطابقة في البيانات المخزّنة. <a href="/">العودة إلى المنصة</a></p>',
                     noindex=True)
