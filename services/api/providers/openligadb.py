"""OpenLigaDB provider (no API key) — German football domain.

OpenLigaDB (https://api.openligadb.de) is a community-run open API for
German football. Verified live from this environment on 2026-11-28:
``getmatchdata/bl1`` and ``getbltable/bl1/{season}`` return HTTP 200
with real current-season data, no key required.

Domain of responsibility (see docs/PROVIDERS.md): Bundesliga and
2. Bundesliga fixtures/results/tables as an INDEPENDENT second source
for German football — it cross-checks ESPN's ger.1/ger.2 coverage and
its goal-scorer records enrich the canonical match. Scores/status are
merged under the shared priority rules (ESPN keeps live-score
priority); identity is resolved by services.api.providers.identity, so
an OpenLigaDB record for a match ESPN already stored MERGES into the
existing canonical record instead of duplicating it.

Parsing is pure and fixture-testable. Nothing is fabricated: an
unfinished match reports status NS and no score (OpenLigaDB exposes
in-progress results without a reliable live flag, so we never guess
a live state).
"""
from __future__ import annotations

import json, urllib.request
from typing import Any

BASE = 'https://api.openligadb.de'
SOURCE = 'openligadb'
MAX_BYTES = 8 * 1024 * 1024

# shortcut -> (display league name in the platform vocabulary, country)
LEAGUES: dict[str, tuple[str, str]] = {
    'bl1': ('Bundesliga', 'Germany'),
    'bl2': ('2. Bundesliga', 'Germany'),
}
DEFAULT_LEAGUES = list(LEAGUES)


class OpenLigaDbError(RuntimeError):
    pass


def _fetch_json(url: str, timeout: float = 12.0) -> Any:
    req = urllib.request.Request(url, headers={'Accept': 'application/json',
                                               'User-Agent': 'KOOORA-PRO/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BYTES + 1)
    except Exception as exc:
        raise OpenLigaDbError(f'OpenLigaDB request failed: {exc}') from exc
    if len(raw) > MAX_BYTES:
        raise OpenLigaDbError('OpenLigaDB response too large')
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise OpenLigaDbError('OpenLigaDB returned invalid JSON') from exc


def parse_matches(payload: Any, shortcut: str = 'bl1') -> list[dict]:
    """Parse a getmatchdata payload into canonical match records."""
    league_name, country = LEAGUES.get(shortcut, ('Bundesliga', 'Germany'))
    records = []
    for item in payload or []:
        if not isinstance(item, dict):
            continue
        team1, team2 = item.get('team1') or {}, item.get('team2') or {}
        home, away = str(team1.get('teamName') or '').strip(), str(team2.get('teamName') or '').strip()
        kickoff = item.get('matchDateTimeUTC') or item.get('matchDateTime')
        if not home or not away or not kickoff:
            continue
        finished = bool(item.get('matchIsFinished'))
        home_score = away_score = None
        if finished:
            for result in item.get('matchResults') or []:
                if result.get('resultTypeID') == 2:  # final result
                    home_score, away_score = result.get('pointsTeam1'), result.get('pointsTeam2')
        events = []
        prev1 = prev2 = 0
        # Goal records are only trusted once the match is finished:
        # OpenLigaDB can carry in-progress goals while matchIsFinished
        # is still false, and we never publish an unverified state.
        # Audit cycle 120: the event type uses the canonical lowercase
        # vocabulary ('goal' / 'penalty_goal' / 'own_goal', as ESPN's
        # parse_summary does) — the old 'GOAL' for every goal credited
        # own goals to the wrong player (live proof, match 83156:
        # Vagnoman 52' for Stuttgart, then 57' own goal for Bayern).
        # Each goal also carries its stable provider id so save_match
        # can persist it into the events table idempotently.
        for goal in sorted((item.get('goals') or []) if finished else [],
                           key=lambda g: g.get('matchMinute') or 0):
            scorer = str(goal.get('goalGetterName') or '').strip()
            s1, s2 = goal.get('scoreTeam1') or 0, goal.get('scoreTeam2') or 0
            # The side whose cumulative score increased scored the goal.
            team = home if s1 > prev1 else away if s2 > prev2 else None
            prev1, prev2 = max(prev1, s1), max(prev2, s2)
            if not scorer:
                continue
            if goal.get('isOwnGoal'):
                kind, detail = 'own_goal', 'Own goal'
            elif goal.get('isPenalty'):
                kind, detail = 'penalty_goal', 'Penalty goal'
            else:
                kind, detail = 'goal', 'Goal'
            event = {'minute': goal.get('matchMinute'), 'type': kind,
                     'detail': detail, 'team': team,
                     'player': scorer, 'source': SOURCE}
            if goal.get('goalID') is not None:
                event['id'] = f'openligadb-goal-{goal.get("goalID")}'
            events.append(event)
        records.append({
            'id': f'openligadb-{item.get("matchID")}',
            'home': home, 'away': away,
            'home_score': home_score, 'away_score': away_score,
            'status': 'FT' if finished else 'NS', 'minute': None,
            'kickoff': str(kickoff), 'league': league_name, 'country': country,
            'source': SOURCE, 'demo': False, 'events': events,
            'home_logo': team1.get('teamIconUrl'), 'away_logo': team2.get('teamIconUrl'),
        })
    return records


def parse_table(payload: Any, shortcut: str = 'bl1') -> list[dict]:
    """Parse a getbltable payload into standing rows."""
    rows = []
    for item in payload or []:
        if not isinstance(item, dict) or not item.get('teamName'):
            continue
        rows.append({'team': item['teamName'], 'played': item.get('matches'),
                     'won': item.get('won'), 'drawn': item.get('draw'),
                     'lost': item.get('lost'), 'goals_for': item.get('goals'),
                     'goals_against': item.get('opponentGoals'),
                     'goal_difference': item.get('goalDiff'),
                     'points': item.get('points'), 'source': SOURCE})
    return rows


def fetch_matches(shortcut: str = 'bl1', season: int | None = None) -> list[dict]:
    url = f'{BASE}/getmatchdata/{shortcut}' + (f'/{season}' if season else '')
    return parse_matches(_fetch_json(url), shortcut)


def fetch_table(shortcut: str = 'bl1', season: int = 2026) -> list[dict]:
    return parse_table(_fetch_json(f'{BASE}/getbltable/{shortcut}/{season}'), shortcut)
