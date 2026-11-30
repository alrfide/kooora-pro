"""Phase 3 (surpass plan): KOOORA PRO player ratings — published model.

Every rating is computed ONLY from facts persisted in Phase 2 (lineups
and named events) plus the match scoreline, using the weights below.
The methodology is published in full at docs/RATINGS_METHODOLOGY.md and
served by /api/ratings/methodology; every rating carries its component
breakdown so any number can be re-derived by hand. There are no hidden
weights and no manual adjustments.

Model v1.0 limitations (declared in the methodology): the source has no
per-player defensive statistics, exact minutes are unknown, and there
is no opponent/competition strength weighting.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

VERSION = '1.0'
SOURCE = 'kooora-pro-ratings'
WEIGHTS = {
    'base': 6.0,
    'goal': 1.2,
    'penalty_goal': 0.9,
    'assist': 0.8,
    'own_goal': -1.0,
    'yellow_card': -0.4,
    'red_card': -1.5,
    'clean_sheet_gk_def': 0.6,
    'clean_sheet_mid': 0.2,
    'team_win': 0.2,
    'team_loss': -0.1,
}
MIN_RATING, MAX_RATING = 1.0, 10.0


def position_group(position: Any) -> str:
    """Group a source-listed position by its published prefix table.

    ESPN codes include CD-L/CD-R (centre defence) and CM (centre
    midfield), so a single leading letter is not enough: G -> GK;
    CD/CB/LB/RB/LWB/RWB/WB -> DEF; LW/RW/CF/ST/F -> FWD;
    DM/CM/LM/RM/AM/M -> MID; anything else -> UNK.
    """
    code = str(position or '').strip().upper()
    if not code:
        return 'UNK'
    if code.startswith('G'):
        return 'GK'
    if code.startswith(('CD', 'CB', 'LB', 'RB', 'LWB', 'RWB', 'WB')) or code == 'D':
        return 'DEF'
    if code.startswith(('LW', 'RW', 'CF', 'ST')) or code.startswith('F'):
        return 'FWD'
    if code.startswith(('DM', 'CM', 'LM', 'RM', 'AM')) or code.startswith('M'):
        return 'MID'
    if code.startswith('D'):
        return 'DEF'
    return 'UNK'


def _clamp(value: float) -> float:
    return round(max(MIN_RATING, min(MAX_RATING, value)), 1)


def _grouped(store) -> tuple[dict, dict]:
    """All persisted espn lineups/events, grouped by fixture id (one pass
    over the store, shared by the season and team-of-the-week builders)."""
    lineups_by: dict[str, list] = defaultdict(list)
    events_by: dict[str, list] = defaultdict(list)
    for row in store.source_records('espn', 'lineup'):
        payload = row['payload']
        if not isinstance(payload, dict):
            continue
        lineups_by[str(payload.get('fixture_id') or '')].append(payload)
    for row in store.source_records('espn', 'event'):
        payload = row['payload']
        if not isinstance(payload, dict):
            continue
        events_by[str(payload.get('fixture_id') or payload.get('match_id') or '')].append(payload)
    return lineups_by, events_by


def match_ratings(store, matches_by_id: dict, match_id: str) -> list[dict]:
    """Per-player ratings for one match from its persisted lineups/events.

    Only players who actually appeared (starter or subbed in) receive a
    rating. Returns [] when the match has no persisted player data.
    """
    lineups_by, events_by = _grouped(store)
    return _ratings_from(lineups_by.get(match_id) or [],
                         events_by.get(match_id) or [],
                         matches_by_id.get(match_id) or {})


def _ratings_from(lineups: list, events: list, fixture: dict) -> list[dict]:
    if not lineups:
        return []

    home, away = fixture.get('home'), fixture.get('away')
    home_score, away_score = fixture.get('home_score'), fixture.get('away_score')

    def team_context(team: str) -> tuple[int | None, bool]:
        """(goals conceded, won) for a team name in this fixture."""
        if home_score is None or away_score is None:
            return None, False
        if team == home:
            return away_score, home_score > away_score
        if team == away:
            return home_score, away_score > home_score
        return None, False

    players: dict[str, dict] = {}
    for lineup in lineups:
        if not isinstance(lineup, dict):
            continue
        team = str(lineup.get('team') or '')
        conceded, won = team_context(team)
        lost = (home_score is not None and away_score is not None
                and home_score != away_score and not won
                and team in (home, away))
        entries = lineup.get('players') or []
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            if not (entry.get('starter') or entry.get('subbed_in')):
                continue
            name = str(entry.get('name') or '')
            if not name:
                continue
            breakdown = {'base': WEIGHTS['base']}
            group = position_group(entry.get('position'))
            if entry.get('starter') and conceded == 0:
                if group in ('GK', 'DEF'):
                    breakdown['clean_sheet'] = WEIGHTS['clean_sheet_gk_def']
                elif group == 'MID':
                    breakdown['clean_sheet'] = WEIGHTS['clean_sheet_mid']
            if won:
                breakdown['team_result'] = WEIGHTS['team_win']
            elif lost:
                breakdown['team_result'] = WEIGHTS['team_loss']
            players[name] = {
                'player': name, 'team': team, 'position': entry.get('position'),
                'position_group': group,
                'role': 'starter' if entry.get('starter') else 'substitute',
                'breakdown': breakdown, 'source': SOURCE,
                'methodology_version': VERSION,
            }
    for event in events:
        if not isinstance(event, dict):
            continue
        kind = str(event.get('type') or '')
        actor = str(event.get('player') or '')
        if actor in players and kind in ('goal', 'penalty_goal', 'own_goal',
                                         'yellow_card', 'red_card'):
            key = {'goal': 'goals', 'penalty_goal': 'penalty_goals',
                   'own_goal': 'own_goals', 'yellow_card': 'yellow_cards',
                   'red_card': 'red_cards'}[kind]
            weight_key = {'goals': 'goal', 'penalty_goals': 'penalty_goal',
                          'own_goals': 'own_goal', 'yellow_cards': 'yellow_card',
                          'red_cards': 'red_card'}[key]
            count = players[actor]['breakdown'].get(key, 0) + 1
            players[actor]['breakdown'][key] = count
            players[actor]['breakdown'][key + '_points'] = round(count * WEIGHTS[weight_key], 2)
        assister = str(event.get('assist') or '')
        if assister in players and kind in ('goal', 'penalty_goal'):
            count = players[assister]['breakdown'].get('assists', 0) + 1
            players[assister]['breakdown']['assists'] = count
            players[assister]['breakdown']['assists_points'] = round(count * WEIGHTS['assist'], 2)
    out = []
    for entry in players.values():
        b = entry['breakdown']
        total = (b['base'] + b.get('goals_points', 0) + b.get('penalty_goals_points', 0)
                 + b.get('assists_points', 0) + b.get('own_goals_points', 0)
                 + b.get('yellow_cards_points', 0) + b.get('red_cards_points', 0)
                 + b.get('clean_sheet', 0) + b.get('team_result', 0))
        entry['rating'] = _clamp(total)
        out.append(entry)
    out.sort(key=lambda r: (-r['rating'], r['player'].casefold()))
    return out


def season_ratings(store, matches_by_id: dict, limit: int = 20,
                   min_appearances: int = 1) -> list[dict]:
    """Average match rating per player across all persisted matches."""
    lineups_by, events_by = _grouped(store)
    totals: dict[str, dict] = {}
    for match_id in sorted(lineups_by):
        if not match_id:
            continue
        for entry in _ratings_from(lineups_by[match_id], events_by.get(match_id) or [],
                                   matches_by_id.get(match_id) or {}):
            slot = totals.setdefault(entry['player'], {
                'player': entry['player'], 'team': entry['team'],
                'position_group': entry['position_group'],
                'sum': 0.0, 'appearances': 0, 'best': 0.0})
            slot['sum'] += entry['rating']
            slot['appearances'] += 1
            slot['best'] = max(slot['best'], entry['rating'])
            slot['team'] = entry['team']
    rows = [{'player': s['player'], 'team': s['team'],
             'position_group': s['position_group'],
             'average_rating': round(s['sum'] / s['appearances'], 2),
             'appearances': s['appearances'], 'best_match_rating': s['best'],
             'source': SOURCE, 'methodology_version': VERSION}
            for s in totals.values() if s['appearances'] >= max(1, min_appearances)]
    rows.sort(key=lambda r: (-r['average_rating'], -r['appearances'], r['player'].casefold()))
    return rows[:max(1, int(limit))]


def team_of_the_week(store, matches_by_id: dict) -> dict:
    """Best single-match performances of the last 7 days (anchored at the
    latest stored fixture), one player per slot, formation 4-3-3."""
    lineups_by, events_by = _grouped(store)
    ids = sorted(mid for mid in lineups_by if mid)
    kickoffs = {mid: str((matches_by_id.get(mid) or {}).get('kickoff') or '') for mid in ids}
    dated = [mid for mid in ids if kickoffs[mid]]
    if not dated:
        return {'formation': '4-3-3', 'players': [], 'window': None,
                'source': SOURCE, 'methodology_version': VERSION}
    from datetime import date, timedelta
    anchor = max(kickoffs[mid][:10] for mid in dated)
    start = (date.fromisoformat(anchor) - timedelta(days=7)).isoformat()
    best: dict[str, dict] = {}
    for mid in dated:
        if kickoffs[mid][:10] < start:
            continue
        for entry in _ratings_from(lineups_by.get(mid) or [], events_by.get(mid) or [],
                                   matches_by_id.get(mid) or {}):
            current = best.get(entry['player'])
            if current is None or entry['rating'] > current['rating']:
                best[entry['player']] = {**entry, 'match_id': mid,
                                         'kickoff': kickoffs[mid]}
    quotas = {'GK': 1, 'DEF': 4, 'MID': 3, 'FWD': 3}
    picked: list[dict] = []
    for group, quota in quotas.items():
        candidates = sorted((e for e in best.values() if e['position_group'] == group),
                            key=lambda r: (-r['rating'], r['player'].casefold()))
        picked.extend(candidates[:quota])
    order = {'GK': 0, 'DEF': 1, 'MID': 2, 'FWD': 3}
    picked.sort(key=lambda r: (order.get(r['position_group'], 9), -r['rating']))
    return {'formation': '4-3-3', 'window': {'from': start, 'to': anchor},
            'players': [{'player': e['player'], 'team': e['team'],
                         'position_group': e['position_group'],
                         'rating': e['rating'], 'match_id': e['match_id'],
                         'breakdown': e['breakdown']} for e in picked],
            'source': SOURCE, 'methodology_version': VERSION}


def methodology() -> dict:
    """The published model, served verbatim by /api/ratings/methodology."""
    return {
        'name': 'KOOORA PRO Player Rating',
        'version': VERSION,
        'document': 'docs/RATINGS_METHODOLOGY.md',
        'scale': '1.0-10.0, one decimal, base 6.0 for every player who appeared',
        'weights': WEIGHTS,
        'rules': [
            'Only players who appeared (starter or substituted in) are rated.',
            'Position group comes from the published prefix table over the source-listed position code (G goalkeeper; CD/CB/LB/RB defence; DM/CM/AM midfield; F/CF/ST/LW/RW forward).',
            'Clean-sheet points require a start and zero goals conceded by the player team.',
            'Season rating is the mean of match ratings; appearances are always shown beside it.',
            'Team of the Week uses each player best single-match rating in the window, formation 4-3-3.',
        ],
        'inputs': ['persisted lineups (starter, subbed in/out)', 'persisted named events (goals, penalty goals, assists, own goals, cards)', 'match scoreline'],
        'limitations': [
            'Event-based model: the source supplies no per-player passes, shots or defensive actions.',
            'Exact minutes played are unknown; appearance type is the only exposure signal.',
            'No opponent or competition strength weighting in v1.0.',
        ],
    }
