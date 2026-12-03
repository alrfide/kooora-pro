"""OpenFootball football.json provider — the historical backbone.

football.json (https://github.com/openfootball/football.json) is a
community-maintained archive of structured football data published
under **CC0-1.0** (verified in the Phase 1 audit via the GitHub API
license field and the repo's LICENSE.md): public domain, no API key,
no rate limit, commercial use allowed. It is an ARCHIVE source — it
carries complete past seasons and the current season as of its last
push — so this provider owns the ``historical_results`` domain and
must never be treated as a live or same-day source.

Records flow through the same de-duplication upsert as every other
provider (``services.api.sync.multi_provider.upsert_records``): the
canonical match key (normalised teams + UTC date + league) merges a
football.json record into an ESPN/OpenLigaDB record for the same
fixture instead of duplicating it, and re-running an import inserts
0 records. Field priority (``base.FIELD_PRIORITY``) ranks football-json
below the live providers for scores/status, so it can never overwrite
a live provider's fresher view of a current fixture.

Default import set (deliberately bounded, see docs/PROVIDERS.md):
the five leagues that map 1:1 onto the platform's ESPN top-5 slugs
(en.1, es.1, it.1, de.1, fr.1) for seasons 2022-23 .. 2025-26 —
20 static files, ~5,800 matches, a few seconds of fetch+upsert.
Older seasons (back to 2010-11) and the other 18 league files per
season are available via --seasons/--leagues when wanted.

Payload notes (verified live 2026-11-28 against the real files):
``{name, matches: [{round, date, time?, team1, team2, score, goals1?,
goals2?}]}`` where ``score`` is either ``{ft: [h, a], ht: [h, a]}``
(most leagues) or a bare ``[h, a]`` full-time list (Serie A 2025-26),
and is absent for unplayed matches. Some files carry per-goal
``goals1``/``goals2`` arrays ({name, minute, score1, score2, penalty?,
owngoal?}); where present they become GOAL events, where absent no
events are invented. Team names are mapped to the platform's ESPN
vocabulary via TEAM_ALIASES (verified against the 2025-26 files) plus
a trailing FC/CF suffix strip, so historical team rows line up with
the live ones for the clubs that matter most.
"""
from __future__ import annotations

import json, urllib.request
from typing import Any

from services.api.providers.identity import team_key

BASE = 'https://raw.githubusercontent.com/openfootball/football.json/master'
SOURCE = 'football-json'
MAX_BYTES = 16 * 1024 * 1024

# file code -> (display league name in the platform vocabulary, country)
LEAGUES: dict[str, tuple[str, str]] = {
    'en.1': ('Premier League', 'England'),
    'en.2': ('Championship', 'England'),
    'en.3': ('League One', 'England'),
    'en.4': ('League Two', 'England'),
    'es.1': ('La Liga', 'Spain'),
    'es.2': ('Segunda División', 'Spain'),
    'it.1': ('Serie A', 'Italy'),
    'it.2': ('Serie B', 'Italy'),
    'de.1': ('Bundesliga', 'Germany'),
    'de.2': ('2. Bundesliga', 'Germany'),
    'fr.1': ('Ligue 1', 'France'),
    'fr.2': ('Ligue 2', 'France'),
    'nl.1': ('Eredivisie', 'Netherlands'),
    'pt.1': ('Primeira Liga', 'Portugal'),
    'be.1': ('Belgian Pro League', 'Belgium'),
    'sco.1': ('Scottish Premiership', 'Scotland'),
    'tr.1': ('Süper Lig', 'Türkiye'),
    'at.1': ('Austrian Bundesliga', 'Austria'),
    'gr.1': ('Greek Super League', 'Greece'),
}
DEFAULT_LEAGUES = ['en.1', 'es.1', 'it.1', 'de.1', 'fr.1']
DEFAULT_SEASONS = ['2022-23', '2023-24', '2024-25', '2025-26']

# Raw football.json club name -> platform (ESPN) display name. Only
# names whose normalised keys would otherwise diverge from the ESPN
# vocabulary (verified against the real 2025-26 season files and the
# ESPN slug vocabularies, 2026-11-28). Identity mappings are included
# where they shield a name from the generic suffix strip below.
TEAM_ALIASES: dict[str, str] = {
    'Club Atlético de Madrid': 'Atlético Madrid',
    'Real Betis Balompié': 'Real Betis',
    'RCD Espanyol de Barcelona': 'Espanyol',
    'RC Celta de Vigo': 'Celta Vigo',
    'RCD Mallorca': 'Mallorca',
    'Deportivo Alavés': 'Alavés',
    'Real Sociedad de Fútbol': 'Real Sociedad',
    'Rayo Vallecano de Madrid': 'Rayo Vallecano',
    'Levante UD': 'Levante',
    'FC Barcelona': 'Barcelona',
    'Olympique Lyonnais': 'Lyon',
    'Olympique de Marseille': 'Marseille',
    'Stade Rennais FC 1901': 'Rennes',
    'Racing Club de Lens': 'Lens',
    'Stade Brestois 29': 'Brest',
    'Lille OSC': 'Lille',
    'OGC Nice': 'Nice',
    'AJ Auxerre': 'Auxerre',
    'Angers SCO': 'Angers',
    'AS Monaco FC': 'Monaco',
    'Paris FC': 'Paris FC',
    'FC Internazionale Milano': 'Inter',
    'Atalanta BC': 'Atalanta',
    'Parma Calcio 1913': 'Parma',
    'Udinese Calcio': 'Udinese',
    'US Sassuolo Calcio': 'Sassuolo',
    'SSC Napoli': 'Napoli',
    'Genoa CFC': 'Genoa',
    'ACF Fiorentina': 'Fiorentina',
    'Cagliari Calcio': 'Cagliari',
    'FC Bayern München': 'Bayern Munich',
    'Borussia Mönchengladbach': 'Borussia Monchengladbach',
}


class FootballJsonError(RuntimeError):
    pass


def file_url(season: str, code: str) -> str:
    return f'{BASE}/{season}/{code}.json'


def _fetch_json(url: str, timeout: float = 20.0) -> Any:
    req = urllib.request.Request(url, headers={'Accept': 'application/json',
                                                 'User-Agent': 'KOOORA-PRO/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BYTES + 1)
    except Exception as exc:
        raise FootballJsonError(f'football.json request failed: {exc}') from exc
    if len(raw) > MAX_BYTES:
        raise FootballJsonError('football.json response too large')
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise FootballJsonError('football.json returned invalid JSON') from exc


def display_team_name(raw: Any) -> str:
    """Map a football.json club name to the platform vocabulary."""
    name = str(raw or '').strip()
    if name in TEAM_ALIASES:
        return TEAM_ALIASES[name]
    for suffix in (' FC', ' CF'):
        if name.endswith(suffix) and len(name) > len(suffix) + 1:
            return name[:-len(suffix)]
    return name


def _team_name(value: Any) -> str:
    if isinstance(value, dict):
        return display_team_name(value.get('name') or value.get('team') or '')
    return display_team_name(value)


def _score_pair(value: Any) -> tuple[int, int] | None:
    if isinstance(value, (list, tuple)) and len(value) == 2:
        try:
            return int(value[0]), int(value[1])
        except (TypeError, ValueError):
            return None
    return None


def _parse_goals(item: dict, home: str, away: str) -> list[dict]:
    """Goal events from the optional goals1/goals2 arrays (never invented)."""
    events = []
    for key, team in (('goals1', home), ('goals2', away)):
        for goal in item.get(key) or []:
            if not isinstance(goal, dict):
                continue
            scorer = str(goal.get('name') or '').strip()
            if not scorer:
                continue
            # Audit cycle 120: canonical lowercase vocabulary, as
            # ESPN's parse_summary emits it — an own goal must never
            # read as a scored goal once save_match persists these
            # events into the events table (rankings/top scorers).
            if goal.get('owngoal'):
                kind, detail = 'own_goal', 'Own goal'
            elif goal.get('penalty'):
                kind, detail = 'penalty_goal', 'Penalty goal'
            else:
                kind, detail = 'goal', 'Goal'
            events.append({'minute': goal.get('minute'), 'type': kind,
                           'detail': detail, 'team': team,
                           'player': scorer, 'source': SOURCE})
    return sorted(events, key=lambda e: (e.get('minute') or 0, e['player']))


def parse_matches(payload: Any, season: str, code: str) -> list[dict]:
    """Parse one season file into canonical match records."""
    league_name, country = LEAGUES.get(code, (code, ''))
    records = []
    for item in (payload or {}).get('matches') or []:
        if not isinstance(item, dict):
            continue
        home, away = _team_name(item.get('team1')), _team_name(item.get('team2'))
        day = str(item.get('date') or '').strip()
        if not home or not away or len(day) < 10:
            continue
        time_part = str(item.get('time') or '').strip()
        kickoff = f'{day}T{time_part}:00Z' if len(time_part) == 5 else f'{day}T00:00:00Z'
        score = item.get('score')
        ft = _score_pair(score.get('ft')) if isinstance(score, dict) else _score_pair(score)
        home_score, away_score = ft if ft else (None, None)
        record_id = (f'football-json-{code}-{day}-'
                     f'{team_key(home)}-vs-{team_key(away)}').replace(' ', '-')
        records.append({
            'id': record_id,
            'home': home, 'away': away,
            'home_score': home_score, 'away_score': away_score,
            'status': 'FT' if ft else 'NS', 'minute': 90 if ft else None,
            'kickoff': kickoff, 'league': league_name, 'country': country,
            'source': SOURCE, 'demo': False,
            'events': _parse_goals(item, home, away),
            'season': season, 'round': item.get('round'),
        })
    return records


def fetch_matches(season: str, code: str) -> list[dict]:
    return parse_matches(_fetch_json(file_url(season, code)), season, code)
