"""football-data.org provider (API v4) — ADOPT-CONDITIONAL skeleton.

Phase 1 audit verdict (§B.1): a genuinely useful independent
fixtures/results/standings source for the top competitions, but real
data requires a **free registered API token** that only the account
owner can create (email registration, no card for the free tier).
This adapter is therefore built but DISABLED:

* ``enabled()`` is True only when ``FOOTBALL_DATA_TOKEN`` is set.
* Every ``fetch_*`` raises :class:`FootballDataError` BEFORE any
  network call when the token is unset — the module provably makes
  zero requests while disabled (the test suite patches urlopen to
  explode and asserts it is never reached).
* Parsing is pure and covered by tests against v4-schema fixtures.

Free-tier facts from the audit probe (2026-11-28): the competitions
list answers without a token; data endpoints return 403 without one;
response headers expose ``X-Requests-Available`` /
``X-RequestCounter-Reset``; the documented free limit is 10 calls/min
— this adapter is written for scheduled syncs (a handful of calls per
run), never for request-path fan-out. Whether the free tier's terms
grant commercial use was UNVERIFIED in the audit and must be confirmed
from the provider's terms before the token is activated in
production; the registry entry stays ``requires_key=True`` and the
sync script reports ``disabled`` until then.

Domains when activated: fixtures / results / standings as an
independent cross-check to ESPN for its competition set. It never
owns live scores in the merge priority (delayed on the free tier).
"""
from __future__ import annotations

import json, os, urllib.parse, urllib.request
from typing import Any

BASE = 'https://api.football-data.org/v4'
SOURCE = 'football-data'
MAX_BYTES = 5 * 1024 * 1024

# v4 competition code -> (display league name in the platform vocabulary, country)
COMPETITIONS: dict[str, tuple[str, str]] = {
    'PL': ('Premier League', 'England'),
    'ELC': ('Championship', 'England'),
    'PD': ('La Liga', 'Spain'),
    'SA': ('Serie A', 'Italy'),
    'BL1': ('Bundesliga', 'Germany'),
    'FL1': ('Ligue 1', 'France'),
    'DED': ('Eredivisie', 'Netherlands'),
    'PPL': ('Primeira Liga', 'Portugal'),
    'CL': ('UEFA Champions League', 'Europe'),
    'EL': ('UEFA Europa League', 'Europe'),
}
DEFAULT_COMPETITIONS = list(COMPETITIONS)

_STATUS_MAP = {
    'SCHEDULED': 'NS', 'TIMED': 'NS', 'IN_PLAY': '2H', 'PAUSED': 'HT',
    'FINISHED': 'FT', 'POSTPONED': 'PST', 'SUSPENDED': 'SUSP',
    'CANCELLED': 'CANC', 'AWARDED': 'FT',
}


class FootballDataError(RuntimeError):
    pass


def token() -> str:
    return (os.getenv('FOOTBALL_DATA_TOKEN', '') or '').strip()


def enabled() -> bool:
    """True only when the owner has registered and configured a token."""
    return bool(token())


def _fetch_json(path: str, timeout: float = 12.0) -> Any:
    auth = token()
    if not auth:
        # Hard rule: no token, no network. The sync script reports the
        # provider as disabled and exits without touching the API.
        raise FootballDataError(
            'FOOTBALL_DATA_TOKEN is not set — football-data.org adapter is '
            'disabled (owner must register a free token first); no request was made')
    req = urllib.request.Request(BASE + path, headers={
        'Accept': 'application/json', 'User-Agent': 'KOOORA-PRO/1.0',
        'X-Auth-Token': auth})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BYTES + 1)
    except Exception as exc:
        raise FootballDataError(f'football-data.org request failed: {exc}') from exc
    if len(raw) > MAX_BYTES:
        raise FootballDataError('football-data.org response too large')
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise FootballDataError('football-data.org returned invalid JSON') from exc


def parse_matches(payload: Any, code: str) -> list[dict]:
    """Parse a v4 competition-matches payload into canonical records."""
    league_name, country = COMPETITIONS.get(code, (code, ''))
    competition = (payload or {}).get('competition') or {}
    if competition.get('name'):
        league_name = competition['name']
    records = []
    for item in (payload or {}).get('matches') or []:
        if not isinstance(item, dict):
            continue
        home = str((item.get('homeTeam') or {}).get('name') or '').strip()
        away = str((item.get('awayTeam') or {}).get('name') or '').strip()
        kickoff = item.get('utcDate')
        if not home or not away or not kickoff:
            continue
        status = _STATUS_MAP.get(str(item.get('status') or '').upper(), 'NS')
        full_time = (item.get('score') or {}).get('fullTime') or {}
        finished = status == 'FT'
        records.append({
            'id': f'football-data-{item.get("id")}',
            'home': home, 'away': away,
            'home_score': full_time.get('home') if finished else None,
            'away_score': full_time.get('away') if finished else None,
            'status': status, 'minute': None,
            'kickoff': str(kickoff), 'league': league_name, 'country': country,
            'source': SOURCE, 'demo': False, 'events': [],
        })
    return records


def parse_standings(payload: Any, code: str) -> list[dict]:
    """Parse a v4 standings payload (TOTAL table) into standing rows."""
    rows = []
    for table in (payload or {}).get('standings') or []:
        if table.get('type') not in (None, 'TOTAL'):
            continue
        for item in table.get('table') or []:
            team = (item.get('team') or {}).get('name')
            if not team:
                continue
            rows.append({'team': team, 'played': item.get('playedGames'),
                         'won': item.get('won'), 'drawn': item.get('draw'),
                         'lost': item.get('lost'), 'goals_for': item.get('goalsFor'),
                         'goals_against': item.get('goalsAgainst'),
                         'goal_difference': item.get('goalDifference'),
                         'points': item.get('points'), 'source': SOURCE})
    return rows


def parse_teams(payload: Any, code: str) -> list[dict]:
    """Parse a v4 competition-teams payload into team descriptors."""
    teams = []
    for item in (payload or {}).get('teams') or []:
        name = str(item.get('name') or '').strip()
        if not name:
            continue
        teams.append({'name': name, 'short_name': item.get('shortName'),
                      'venue': item.get('venue'), 'founded': item.get('founded'),
                      'crest': item.get('crest'),
                      'football_data_id': str(item['id']) if item.get('id') else None,
                      'source': SOURCE})
    return teams


def fetch_matches(code: str) -> list[dict]:
    path = f'/competitions/{urllib.parse.quote(code)}/matches'
    return parse_matches(_fetch_json(path), code)


def fetch_standings(code: str) -> list[dict]:
    path = f'/competitions/{urllib.parse.quote(code)}/standings'
    return parse_standings(_fetch_json(path), code)


def fetch_teams(code: str) -> list[dict]:
    path = f'/competitions/{urllib.parse.quote(code)}/teams'
    return parse_teams(_fetch_json(path), code)
