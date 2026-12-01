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

import json, os, re, urllib.parse, urllib.request
from typing import Any

from services.api.providers.identity import team_key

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


def _identity_matches(team: dict, wanted_key: str) -> bool:
    """True when a raw searchteams record IS the requested club.

    Identity is the canonical team_key of the club's own name or of
    any of its declared alternate names — never a substring or a
    namesake (searching "Inter" returns CF Intercity, whose key
    "intercity" is not "inter", so it can never be filed as Inter).

    Sport/gender guard (daily audit cycle 90, 2026-12-01): the
    platform syncs men's soccer clubs only, and poison rows were
    filed because a namesake from another sport — or a women's team
    — shares the club's exact name (Nottingham Forest Netball
    idTeam 148600, AS Monaco Basket 136263, Lille field hockey
    151561, AFC Bournemouth Women 153814). A record whose declared
    sport is not Soccer, or whose declared gender is not Male, can
    never be the requested club. Records that declare neither field
    (older fixtures) are still accepted — the guard rejects only a
    positively wrong sport or gender, never an absent one.
    """
    sport = str(team.get('strSport') or '').strip().casefold()
    if sport and sport != 'soccer':
        return False
    gender = str(team.get('strGender') or '').strip().casefold()
    if gender and gender != 'male':
        return False
    if team_key(team.get('strTeam')) == wanted_key:
        return True
    for part in str(team.get('strTeamAlternate') or '').split(','):
        if part.strip() and team_key(part) == wanted_key:
            return True
    return False


def parse_team(payload: Any, requested_name: str | None = None) -> dict | None:
    """Parse a searchteams payload into a canonical team-metadata dict.

    With ``requested_name`` the payload is scanned for the record whose
    identity matches the request (see _identity_matches); when no
    record matches, None is returned — a namesake is never filed under
    the requested club. Without it, the legacy first result is used.
    """
    teams = (payload or {}).get('teams') or []
    if not teams:
        return None
    if requested_name is None:
        team = teams[0]
    else:
        wanted = team_key(requested_name)
        team = next((t for t in teams if _identity_matches(t, wanted)), None)
        if team is None:
            return None
    aliases = [part.strip() for part in str(team.get('strTeamAlternate') or '').split(',')
               if part.strip() and part.strip() != team.get('strTeam')]
    return {
        'name': team.get('strTeam'), 'short_name': team.get('strTeamShort'),
        'aliases': aliases,
        'badge': team.get('strBadge'), 'logo': team.get('strBadge'),
        'venue': team.get('strStadium'),
        # The live API no longer returns strStadiumLocation (absent in
        # current searchteams responses; the stored fixture carries it
        # as null) — the location now arrives as strLocation
        # (e.g. "Holloway, London, England" for Arsenal). Reading only
        # the retired key stored venue_location=null for every club
        # (live Neon 2026-11-29: 0 of 160 team entities had one).
        'venue_location': team.get('strStadiumLocation') or team.get('strLocation'),
        'formed_year': _int(team.get('intFormedYear')),
        'league': team.get('strLeague'), 'country': team.get('strCountry'),
        'thesportsdb_id': str(team.get('idTeam')) if team.get('idTeam') else None,
        'espn_id': str(team.get('idESPN')) if team.get('idESPN') else None,
        'api_football_id': str(team.get('idAPIfootball')) if team.get('idAPIfootball') else None,
        'source': SOURCE,
    }


def parse_players(payload: Any) -> list[dict]:
    """Parse a lookup_all_players payload into squad/bio records.

    Cross-sport guard (audit cycle 95, 2026-12-01): a roster fetched
    for a wrong-sport team id used to file its players under the
    football club — Latavious Williams (Basketball, Center) was stored
    as an Al Ittihad footballer because the stored team id was the
    basketball club's (151922). Any player whose payload states a
    sport other than Soccer is dropped here, before filing. A missing
    strSport is kept (older payloads/fixtures carry none) — only an
    explicit non-soccer sport is evidence of poison.
    """
    players = []
    for item in (payload or {}).get('player') or []:
        name = str(item.get('strPlayer') or '').strip()
        position = item.get('strPosition')
        sport = item.get('strSport')
        if sport and str(sport).casefold() != 'soccer':
            continue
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
    """Fetch one club's metadata, retrying search spellings.

    Tries each spelling from search_spellings(name) until one returns
    a record whose identity matches the requested club; a provider
    error aborts (a throttle would hit every spelling alike). Retries
    cost extra calls ONLY on the no-match path — a club that resolves
    on the first spelling still costs exactly one request.
    """
    for spelling in search_spellings(name):
        url = f'{base_url()}/searchteams.php?t={urllib.parse.quote(spelling)}'
        meta = parse_team(_fetch_json(url), requested_name=name)
        if meta is not None:
            return meta
    return None


# Generic club tokens dropped when building a fallback search spelling.
# Mirrors services.api.providers.identity._GENERIC_TOKENS (the same set
# the canonical team_key drops); kept local so this provider module
# stays importable without the identity module's provider registry.
_SEARCH_GENERIC_TOKENS = frozenset({
    'fc', 'cf', 'sc', 'afc', 'sv', 'vfl', 'vfb', 'tsg', 'fk', 'sk',
    'ac', 'as', 'us', 'ss', 'cd', 'sd', 'ca', 'club', 'the', 'fsv', 'bsc',
})


def search_spellings(name: str) -> list[str]:
    """Search spellings to try, in order, for one club name.

    TheSportsDB's searchteams.php is spelling-sensitive in ways the
    canonical team_key is not — two live clubs proved it (2026-11-29):
    "Paris Saint-Germain" (hyphenated) returns {"teams": null} while
    "Paris Saint Germain" returns the real club (idTeam 133714), and
    "FC Porto" returns only the women's volleyball namesake while
    "Porto" returns the men's soccer club (idTeam 134114). Every
    spelling is still identity-verified against the ORIGINAL name
    (parse_team with requested_name), so a retry can never file a
    namesake under the requested club.
    """
    variants: list[str] = []

    def add(value: str) -> None:
        value = ' '.join(value.split())
        if value and value not in variants:
            variants.append(value)

    add(name)
    add(name.replace('-', ' '))
    tokens = [t for t in re.split(r'[\s\-]+', name)
              if t.lower() not in _SEARCH_GENERIC_TOKENS]
    if tokens:
        add(' '.join(tokens))
    return variants


def fetch_squad(thesportsdb_team_id: str) -> list[dict]:
    url = f'{base_url()}/lookup_all_players.php?id={urllib.parse.quote(str(thesportsdb_team_id))}'
    return parse_players(_fetch_json(url))
