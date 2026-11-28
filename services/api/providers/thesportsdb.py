"""TheSportsDB provider (free tier) — club & player metadata domain.

TheSportsDB (https://www.thesportsdb.com) free API. Verified live from
this environment on 2026-11-28: the retired free key "3" returns
HTTP 403; the current documented public test key "123" returns
HTTP 200 with full team records (badge, stadium, formed year, ESPN and
API-Football cross-ids, alternate names) and squad lists via
``lookup_all_players.php?id=<idTeam>``. Override the key with the
THESPORTSDB_KEY environment variable.

Domain of responsibility (see docs/PROVIDERS.md): metadata ONLY —
badges, venues/stadiums, formed year, alternate names (which feed the
dedup alias layer), squad membership and player bios. This provider
NEVER supplies scores, fixture status or kickoff times, and the merge
priority table in base.py enforces that.

Parsing is pure and fixture-testable; nothing is fabricated — fields a
record does not carry stay None.
"""
from __future__ import annotations

import json, os, urllib.parse, urllib.request
from typing import Any

SOURCE = 'thesportsdb'
MAX_BYTES = 4 * 1024 * 1024
# Positions TheSportsDB lists for non-playing staff in squad responses.
STAFF_POSITIONS = {'manager', 'coach', 'assistant coach', 'head coach'}


def _key() -> str:
    return (os.getenv('THESPORTSDB_KEY', '') or '123').strip()


def base_url() -> str:
    return f'https://www.thesportsdb.com/api/v1/json/{_key()}'


class TheSportsDbError(RuntimeError):
    pass


def _fetch_json(url: str, timeout: float = 12.0) -> Any:
    req = urllib.request.Request(url, headers={'Accept': 'application/json',
                                                'User-Agent': 'KOOORA-PRO/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BYTES + 1)
    except Exception as exc:
        raise TheSportsDbError(f'TheSportsDB request failed: {exc}') from exc
    if len(raw) > MAX_BYTES:
        raise TheSportsDbError('TheSportsDB response too large')
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise TheSportsDbError('TheSportsDB returned invalid JSON') from exc


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_team(payload: Any) -> dict | None:
    """Parse a searchteams payload into a canonical team-metadata dict."""
    teams = (payload or {}).get('teams') or []
    if not teams:
        return None
    team = teams[0]
    aliases = [part.strip() for part in str(team.get('strTeamAlternate') or '').split(',')
               if part.strip() and part.strip() != team.get('strTeam')]
    return {
        'name': team.get('strTeam'), 'short_name': team.get('strTeamShort'),
        'aliases': aliases,
        'badge': team.get('strBadge'), 'logo': team.get('strBadge'),
        'venue': team.get('strStadium'),
        'venue_location': team.get('strStadiumLocation'),
        'formed_year': _int(team.get('intFormedYear')),
        'league': team.get('strLeague'), 'country': team.get('strCountry'),
        'thesportsdb_id': str(team.get('idTeam')) if team.get('idTeam') else None,
        'espn_id': str(team.get('idESPN')) if team.get('idESPN') else None,
        'api_football_id': str(team.get('idAPIfootball')) if team.get('idAPIfootball') else None,
        'source': SOURCE,
    }


def parse_players(payload: Any) -> list[dict]:
    """Parse a lookup_all_players payload into squad/bio records."""
    players = []
    for item in (payload or {}).get('player') or []:
        name = str(item.get('strPlayer') or '').strip()
        position = item.get('strPosition')
        if not name or (position and position.casefold() in STAFF_POSITIONS):
            continue
        players.append({
            'name': name, 'position': position,
            'nationality': item.get('strNationality'),
            'date_of_birth': item.get('dateBorn'),
            'photo': item.get('strThumb') or item.get('strCutout'),
            'team': item.get('strTeam'),
            'thesportsdb_id': str(item.get('idPlayer')) if item.get('idPlayer') else None,
            'source': SOURCE,
        })
    return players


def fetch_team(name: str) -> dict | None:
    url = f'{base_url()}/searchteams.php?t={urllib.parse.quote(name)}'
    return parse_team(_fetch_json(url))


def fetch_squad(thesportsdb_team_id: str) -> list[dict]:
    url = f'{base_url()}/lookup_all_players.php?id={urllib.parse.quote(str(thesportsdb_team_id))}'
    return parse_players(_fetch_json(url))
