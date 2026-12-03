"""Phase 2 (surpass plan): persisted ESPN player data.

Feasibility, verified live on 2026-11-27 across 8 competitions: the ESPN
summary payload carries NO per-player statistics block (``boxscore.players``
is empty in every probed match). What it does carry per player is the
match roster (shirt number, position, starter, subbedIn/subbedOut) and
named key events (goals with the assister, cards, substitutions). This
module persists exactly those facts — as parsed by
``services.api.providers.espn.parse_summary`` — and aggregates them into
player profiles. Nothing is inferred: a bench player who never entered
is recorded as squad, never as an appearance; per-player pass/shot/tackle
counts do not exist in this source and are reported as unavailable.

Persistence uses the platform's own extension points:
- canonical store source records (source ``espn``, entity types
  ``event``/``lineup``/``statistics``) whose payloads carry ``fixture_id``
  so ``CanonicalStore.list_match_details`` and the match centre find them;
- the primary ``events`` table, written with the same INSERT OR REPLACE
  the admin event endpoint uses, so the existing top-scorers aggregation
  lights up from real data.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

SOURCE = 'espn'
GOAL_TYPES = {'goal', 'penalty_goal'}


def _slug(text: str) -> str:
    return str(text or '').strip().casefold().replace(' ', '-')


def lineup_external_id(match_id: str, team: str) -> str:
    return f'{match_id}:{_slug(team)}'


def _record(store, entity_type: str, external_id: str, payload: dict) -> str:
    """Insert one source record; report inserted/updated/unchanged."""
    previous = store.get_source_record(SOURCE, entity_type, external_id)
    store.record_source(SOURCE, entity_type, external_id, payload)
    if previous is None:
        return 'inserted'
    return 'unchanged' if previous['payload_hash'] == store.payload_hash(payload) else 'updated'


def persist_summary(store, conn, match_id: str, parsed: dict) -> dict:
    """Persist one parsed ESPN summary (events, lineups, team statistics).

    Idempotent: re-running over the same summary reports ``unchanged``
    and writes no duplicates (canonical records key on
    source+type+external id; primary events key on the event id).
    """
    counts = Counter()
    for event in parsed.get('events') or []:
        payload = {**event, 'fixture_id': match_id}
        counts['events_' + _record(store, 'event', str(event['id']), payload)] += 1
        conn.execute(
            'INSERT OR REPLACE INTO events(id,match_id,minute,type,detail,team,player,source)'
            ' VALUES(?,?,?,?,?,?,?,?)',
            (str(event['id']), match_id, event.get('minute'), str(event.get('type')),
             event.get('detail'), event.get('team'), event.get('player'), SOURCE))
        counts['events_primary'] += 1
    for lineup in parsed.get('lineups') or []:
        payload = {**lineup, 'fixture_id': match_id}
        external = lineup_external_id(match_id, str(lineup.get('team') or ''))
        counts['lineups_' + _record(store, 'lineup', external, payload)] += 1
    for stats in parsed.get('statistics') or []:
        payload = {**stats, 'fixture_id': match_id}
        external = lineup_external_id(match_id, str(stats.get('team') or '')) + ':stats'
        counts['statistics_' + _record(store, 'statistics', external, payload)] += 1
    return dict(counts)


def _player_events(store) -> list[dict]:
    return [row['payload'] for row in store.source_records(SOURCE, 'event')]


def top_assists(store, limit: int = 20) -> list[dict]:
    """Assist leaderboard from persisted goal events (assist is recorded
    on the goal event itself by the ESPN parser)."""
    goals: Counter = Counter()
    matches: dict[tuple, set] = defaultdict(set)
    for payload in _player_events(store):
        if payload.get('type') in GOAL_TYPES and payload.get('assist'):
            key = (str(payload['assist']), str(payload.get('team') or ''))
            goals[key] += 1
            matches[key].add(str(payload.get('fixture_id') or payload.get('match_id') or ''))
    rows = [{'player': player, 'team': team, 'assists': n,
             'matches': len(matches[(player, team)])}
            for (player, team), n in goals.items()]
    rows.sort(key=lambda r: (-r['assists'], r['player'].casefold()))
    return rows[:max(1, int(limit))]


def build_player_profile(store, matches_by_id: dict, player: str,
                         team: str | None = None,
                         extra_events: list[dict] | None = None) -> dict | None:
    """Aggregate one player's persisted facts across all stored matches.

    ``matches_by_id`` maps match id -> the API match record (league,
    kickoff, home, away, scores) used to contextualise each appearance.
    Returns None when the player has no persisted record at all.

    ``extra_events`` (audit cycle 120): rows from the primary events
    table for this player. Scorers known only from stored goal events
    (OpenLigaDB / football-json goals persisted by save_match) have no
    ESPN source records, so without them the leaderboards linked to a
    404 profile. They are merged with the ESPN events and
    de-duplicated by (fixture, minute, type, player) so a goal present
    in both places counts once.
    """
    wanted = str(player or '').strip().casefold()
    if not wanted:
        return None
    wanted_team = str(team or '').strip().casefold() or None

    appearances: dict[str, dict] = {}
    identity: dict[str, Any] = {}
    identity_kickoff = ''
    for row in store.source_records(SOURCE, 'lineup'):
        payload = row['payload']
        if not isinstance(payload, dict):
            continue
        match_id = str(payload.get('fixture_id') or '')
        lineup_team = str(payload.get('team') or '')
        if wanted_team and lineup_team.casefold() != wanted_team:
            continue
        entries = payload.get('players') or []
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            if str(entry.get('name') or '').strip().casefold() != wanted:
                continue
            appeared = bool(entry.get('starter') or entry.get('subbed_in'))
            slot = appearances.setdefault(match_id, {
                'match_id': match_id, 'team': lineup_team,
                'role': 'squad', 'events': []})
            if entry.get('starter'):
                slot['role'] = 'starter'
            elif appeared:
                slot['role'] = 'substitute'
            fixture = matches_by_id.get(match_id) or {}
            kickoff = str(fixture.get('kickoff') or '')
            if kickoff >= identity_kickoff:
                identity_kickoff = kickoff
                identity = {'name': entry.get('name'), 'team': lineup_team,
                            'position': entry.get('position'),
                            'number': entry.get('number')}

    totals = Counter()
    # Audit cycle 120: merge caller-supplied events-table rows with
    # the ESPN source-record events (see the docstring). A goal that
    # exists in both places — an ESPN match whose summary was ingested
    # and whose record also carried the event — is counted once.
    _events = list(_player_events(store))
    if extra_events:
        _seen = {(str(p.get('fixture_id') or p.get('match_id') or ''),
                  p.get('minute'),
                  str(p.get('type') or '').strip().lower(),
                  str(p.get('player') or '').strip().casefold())
                 for p in _events if isinstance(p, dict)}
        for payload in extra_events:
            if not isinstance(payload, dict):
                continue
            _sig = (str(payload.get('fixture_id')
                        or payload.get('match_id') or ''),
                    payload.get('minute'),
                    str(payload.get('type') or '').strip().lower(),
                    str(payload.get('player') or '').strip().casefold())
            if _sig in _seen:
                continue
            _seen.add(_sig)
            _events.append(payload)
    for payload in _events:
        match_id = str(payload.get('fixture_id') or payload.get('match_id') or '')
        event_team = str(payload.get('team') or '')
        is_actor = str(payload.get('player') or '').strip().casefold() == wanted
        is_assist = str(payload.get('assist') or '').strip().casefold() == wanted
        if wanted_team and event_team.casefold() != wanted_team and (is_actor or is_assist):
            # Team filter: keep only events recorded for that team.
            if payload.get('type') in GOAL_TYPES and is_assist and event_team.casefold() != wanted_team:
                is_assist = False
            if is_actor and event_team.casefold() != wanted_team:
                is_actor = False
        if not (is_actor or is_assist):
            continue
        slot = appearances.setdefault(match_id, {
            'match_id': match_id, 'team': event_team, 'role': 'squad', 'events': []})
        kind = str(payload.get('type') or '')
        if is_actor:
            slot['events'].append({'minute': payload.get('minute'), 'type': kind,
                                   'detail': payload.get('detail')})
            if kind in GOAL_TYPES:
                totals['goals'] += 1
            elif kind == 'own_goal':
                totals['own_goals'] += 1
            elif kind == 'yellow_card':
                totals['yellow_cards'] += 1
            elif kind == 'red_card':
                totals['red_cards'] += 1
        if is_assist and kind in GOAL_TYPES:
            totals['assists'] += 1
            slot['events'].append({'minute': payload.get('minute'), 'type': 'assist',
                                   'detail': payload.get('detail')})

    if not appearances and not identity:
        return None
    history = []
    for match_id, slot in appearances.items():
        fixture = matches_by_id.get(match_id) or {}
        played = slot['role'] in ('starter', 'substitute')
        if played:
            totals['appearances'] += 1
            if slot['role'] == 'starter':
                totals['starts'] += 1
        history.append({**slot,
                        'league': fixture.get('league'), 'kickoff': fixture.get('kickoff'),
                        'home': fixture.get('home'), 'away': fixture.get('away'),
                        'home_score': fixture.get('home_score'),
                        'away_score': fixture.get('away_score'),
                        'status': fixture.get('status'), 'played': played})
    history.sort(key=lambda h: str(h.get('kickoff') or ''), reverse=True)
    if not identity and history:
        # Audit cycle 120: events-only players have no lineup identity;
        # the most recent event's team is the honest fallback (the same
        # "latest facts win" rule the lineup path uses via
        # identity_kickoff), so the profile header names a team.
        identity = {'name': player, 'team': history[0].get('team'),
                    'position': None, 'number': None}
    return {
        'player': identity.get('name') or player,
        'team': identity.get('team'), 'position': identity.get('position'),
        'number': identity.get('number'),
        'totals': {'appearances': totals['appearances'], 'starts': totals['starts'],
                   'goals': totals['goals'], 'assists': totals['assists'],
                   'own_goals': totals['own_goals'],
                   'yellow_cards': totals['yellow_cards'],
                   'red_cards': totals['red_cards']},
        'history': history,
        'source': SOURCE,
        'unavailable': ['per-player passes, shots and tackles — not supplied by the ESPN summary feed',
                        'exact minutes played — only substitution events are recorded'],
    }


def _slugify(text: Any) -> str:
    """Local mirror of ``services.api.seo_pages.slugify`` (kept here so
    this module stays importable without the SEO module): casefolded,
    alphanumerics kept (Unicode-aware), runs of anything else collapsed
    to single dashes. The two must stay in sync — see
    test_player_profile_slug.SlugMirrorTests."""
    value = str(text or '').strip().casefold()
    value = ''.join(ch if (ch.isalnum() or ch in '-_') else '-' for ch in value)
    return re.sub(r'-{2,}', '-', value).strip('-') or 'x'


def resolve_player_name_by_slug(store, query: str, team: str | None = None) -> str | None:
    """Resolve a URL slug (``abdallah-sima``) to the stored display name
    (``Abdallah Sima``) so ``/api/players/profile`` accepts the same slug
    form the player SEO page uses (``seo_pages.player_id_for``).

    Only consulted after an exact-name lookup misses, so existing
    callers are unaffected. Scans the stored lineup rosters first, then
    the event actors/assisters (a player can hold a profile from events
    alone). Returns None when no stored name slugifies to the query.
    Poison rows are skipped, never raised (audit cycle 21)."""
    wanted = _slugify(query)
    if not wanted or wanted == 'x':
        return None
    wanted_team = str(team or '').strip().casefold() or None
    for row in store.source_records(SOURCE, 'lineup'):
        payload = row['payload']
        if not isinstance(payload, dict):
            continue
        lineup_team = str(payload.get('team') or '')
        if wanted_team and lineup_team.casefold() != wanted_team:
            continue
        entries = payload.get('players') or []
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get('name') or '').strip()
            if name and _slugify(name) == wanted:
                return name
    for payload in _player_events(store):
        if not isinstance(payload, dict):
            continue
        event_team = str(payload.get('team') or '')
        if wanted_team and event_team.casefold() != wanted_team:
            continue
        for key in ('player', 'assist'):
            name = str(payload.get(key) or '').strip()
            if name and _slugify(name) == wanted:
                return name
    return None
