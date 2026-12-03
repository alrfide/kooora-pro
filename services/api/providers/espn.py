"""ESPN public JSON provider (no API key).

Reads the unofficial public ESPN site API:
  scoreboard: https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard
  standings:  https://site.api.espn.com/apis/v2/sports/soccer/{slug}/standings
  summary:    https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/summary?event={id}
              (Iteration 49: keyEvents timeline, boxscore statistics,
              rosters/lineups, venue — schema notes above parse_summary)
  news:       https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/news?limit={n}
              (Iteration 49: league headlines)

This endpoint is an unofficial public API: suitable for development and
MVP use. The licensed production path remains API-Football (see
APIFOOTBALL_KEY in .env.example).

Network discipline mirrors services/api/connectors/rest.py: stdlib urllib
only, bounded timeout, a 5 MiB response cap and limited retries on
transient HTTP statuses. Parsing functions are pure and unit-testable
with recorded fixtures; no record is ever fabricated — events that
cannot be parsed are skipped, and scheduled matches report no score.

Verified league slugs (scoreboard + standings return HTTP 200 with real
2026-27 data, checked 2026-11-27): eng.1, esp.1, ita.1, ger.1, fra.1,
uefa.champions, usa.1 and ksa.1 (Saudi Pro League). The slug sau.1
returns HTTP 400 from ESPN and is NOT covered.

Phase 1 of the surpass plan (2026-11-27) verified 14 further slugs live
(scoreboard HTTP 200 with real events for all 14; standings rows for the
12 league-format competitions): uefa.europa, uefa.europa.conf, eng.2,
ned.1, por.1, tur.1, bra.1, arg.1, mex.1, conmebol.libertadores, sco.1,
bel.1 — plus the knockout cups eng.fa and esp.copa_del_rey, which have
fixtures but no standings table by nature (see CUP_SLUGS).
"""
from __future__ import annotations

import json, os, re, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

SCOREBOARD_BASE = 'https://site.api.espn.com/apis/site/v2/sports/soccer'
STANDINGS_BASE = 'https://site.api.espn.com/apis/v2/sports/soccer'
SOURCE = 'espn'
MAX_BYTES = 5 * 1024 * 1024
RETRYABLE = {408, 425, 429, 500, 502, 503, 504}

# slug -> (display name, country) in the platform's existing vocabulary.
LEAGUES: dict[str, tuple[str, str]] = {
    'eng.1': ('Premier League', 'England'),
    'esp.1': ('La Liga', 'Spain'),
    'ita.1': ('Serie A', 'Italy'),
    'ger.1': ('Bundesliga', 'Germany'),
    'fra.1': ('Ligue 1', 'France'),
    'uefa.champions': ('UEFA Champions League', 'Europe'),
    'usa.1': ('MLS', 'USA'),
    'ksa.1': ('Saudi Pro League', 'Saudi Arabia'),
    # Phase 1 expansion — verified live on ESPN, 2026-11-27.
    'uefa.europa': ('UEFA Europa League', 'Europe'),
    'uefa.europa.conf': ('UEFA Conference League', 'Europe'),
    'eng.2': ('Championship', 'England'),
    'ned.1': ('Eredivisie', 'Netherlands'),
    'por.1': ('Primeira Liga', 'Portugal'),
    'tur.1': ('Süper Lig', 'Türkiye'),
    'bra.1': ('Brasileirão Série A', 'Brazil'),
    'arg.1': ('Liga Profesional', 'Argentina'),
    'mex.1': ('Liga MX', 'Mexico'),
    'conmebol.libertadores': ('Copa Libertadores', 'South America'),
    'sco.1': ('Scottish Premiership', 'Scotland'),
    'bel.1': ('Belgian Pro League', 'Belgium'),
    'eng.fa': ('FA Cup', 'England'),
    'esp.copa_del_rey': ('Copa del Rey', 'Spain'),
}
# Knockout cups: fixtures exist but there is no standings table by
# nature — ESPN returns HTTP 200 with zero standings entries (verified
# 2026-11-27). Consumers must treat an empty table for these as
# "not applicable", never as missing data.
CUP_SLUGS = {'eng.fa', 'esp.copa_del_rey'}
DEFAULT_LEAGUES = list(LEAGUES)


class EspnError(RuntimeError):
    """Provider failure; carries the HTTP status when one was received."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def enabled() -> bool:
    """Live ESPN mode is opt-in via DATA_PROVIDER=espn."""
    return os.getenv('DATA_PROVIDER', '').strip().lower() == SOURCE


def configured_leagues() -> list[str]:
    """League slugs from ESPN_LEAGUES, defaulting to every verified slug."""
    raw = os.getenv('ESPN_LEAGUES', '').strip()
    if not raw:
        return list(DEFAULT_LEAGUES)
    slugs = [part.strip() for part in raw.split(',') if part.strip()]
    return slugs or list(DEFAULT_LEAGUES)


def resolve_league(value: str | None) -> str | None:
    """Resolve a slug, display name or stored league id to an ESPN slug."""
    if not value:
        return None
    needle = str(value).strip()
    if needle in LEAGUES:
        return needle
    lowered = needle.casefold()
    for slug, (name, _country) in LEAGUES.items():
        if lowered in (name.casefold(), ('league:' + name.lower().replace(' ', '-')).casefold(), slug.casefold()):
            return slug
    return None


def _fetch_json(url: str, timeout: float = 8.0, retries: int = 2) -> Any:
    headers = {'Accept': 'application/json', 'User-Agent': 'KOOORA-PRO/1.0'}
    last: EspnError | None = None
    for attempt in range(max(0, retries) + 1):
        try:
            req = urllib.request.Request(url, headers=headers, method='GET')
            with urllib.request.urlopen(req, timeout=timeout) as response:
                raw = response.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise EspnError('ESPN response exceeds 5 MiB')
                try:
                    return json.loads(raw.decode('utf-8'))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise EspnError('ESPN returned invalid JSON') from exc
        except urllib.error.HTTPError as exc:
            last = EspnError(f'ESPN HTTP {exc.code}', exc.code)
            if exc.code not in RETRYABLE or attempt >= retries:
                raise last
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = EspnError(f'ESPN request failed: {exc}')
            if attempt >= retries:
                raise last
        time.sleep(min(.15 * (2 ** attempt), 1.0))
    raise last or EspnError('ESPN request failed')


def scoreboard_url(slug: str, day: date | None = None) -> str:
    url = f'{SCOREBOARD_BASE}/{urllib.parse.quote(slug)}/scoreboard'
    if day is not None:
        url += '?dates=' + day.strftime('%Y%m%d')
    return url


def standings_url(slug: str) -> str:
    return f'{STANDINGS_BASE}/{urllib.parse.quote(slug)}/standings'


def fetch_scoreboard(slug: str, day: date | None = None) -> dict:
    """Fetch one league scoreboard (one day when ``day`` is given)."""
    payload = _fetch_json(scoreboard_url(slug, day))
    if not isinstance(payload, dict):
        raise EspnError('ESPN scoreboard payload is not an object')
    return payload


def fetch_standings(slug: str) -> dict:
    payload = _fetch_json(standings_url(slug))
    if not isinstance(payload, dict):
        raise EspnError('ESPN standings payload is not an object')
    return payload


_STATUS_BY_NAME = {
    'STATUS_SCHEDULED': 'NS', 'STATUS_PRE': 'NS', 'STATUS_TBD': 'TBD',
    'STATUS_DELAYED': 'TBD',
    'STATUS_IN_PROGRESS': '1H', 'STATUS_FIRST_HALF': '1H',
    'STATUS_HALFTIME': 'HT', 'STATUS_END_OF_PERIOD': 'HT',
    'STATUS_SECOND_HALF': '2H',
    'STATUS_OVERTIME': 'ET', 'STATUS_EXTRA_TIME': 'ET',
    'STATUS_SHOOTOUT': 'P', 'STATUS_PENALTIES': 'P',
    'STATUS_FINAL_PEN': 'PEN', 'STATUS_FULL_TIME_PEN': 'PEN',
    'STATUS_FINAL_AET': 'AET', 'STATUS_FULL_TIME_AET': 'AET',
    'STATUS_FULL_TIME': 'FT', 'STATUS_FINAL': 'FT',
    'STATUS_POSTPONED': 'PST', 'STATUS_SUSPENDED': 'SUSP',
    'STATUS_CANCELED': 'CANC', 'STATUS_CANCELLED': 'CANC',
    'STATUS_ABANDONED': 'ABD',
}


def map_status(status_type: dict, period: int | None = None) -> str:
    """Map an ESPN status type to the platform status vocabulary."""
    name = str(status_type.get('name') or '').upper()
    if name == 'STATUS_IN_PROGRESS':
        # ESPN uses this name for both halves; the period decides.
        return '2H' if (period or 1) >= 2 else '1H'
    if name in _STATUS_BY_NAME:
        return _STATUS_BY_NAME[name]
    state = str(status_type.get('state') or '').lower()
    if state == 'pre':
        return 'NS'
    if state == 'post':
        return 'FT'
    if state == 'in':
        return '2H' if (period or 1) >= 2 else '1H'
    return 'NS'


def _parse_minute(status: dict, state: str) -> int | None:
    if state != 'in':
        return None
    display = str(status.get('displayClock') or '')
    match = re.match(r"\s*(\d+)", display)
    if match:
        return int(match.group(1))
    clock = status.get('clock')
    if isinstance(clock, (int, float)) and clock > 0:
        return int(clock // 60)
    return None


def _parse_score(value: Any, state: str) -> int | None:
    # ESPN reports "0" for scheduled matches; a fixture that has not
    # started has no score and must not be shown as 0-0.
    if state == 'pre':
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _kickoff(raw: Any) -> str | None:
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def team_logo(team: dict) -> str | None:
    """Best logo URL for an ESPN team object, or None when not supplied."""
    logo = team.get('logo')
    if isinstance(logo, str) and logo.strip():
        return logo.strip()
    for entry in team.get('logos') or []:
        if isinstance(entry, dict) and entry.get('href'):
            return str(entry['href'])
    return None


def league_display(payload: dict, slug: str) -> tuple[str, str]:
    if slug in LEAGUES:
        return LEAGUES[slug]
    leagues = payload.get('leagues') or []
    name = str(leagues[0].get('name')) if leagues and leagues[0].get('name') else slug
    return name, ''


def parse_scoreboard(payload: dict, slug: str) -> list[dict]:
    """Parse an ESPN scoreboard payload into platform match records."""
    league, country = league_display(payload, slug)
    out: list[dict] = []
    for event in payload.get('events') or []:
        if not isinstance(event, dict) or not event.get('id'):
            continue
        competitions = event.get('competitions') or []
        if not competitions:
            continue
        competition = competitions[0]
        status = competition.get('status') or {}
        status_type = status.get('type') or {}
        state = str(status_type.get('state') or '').lower()
        competitors = {}
        for entry in competition.get('competitors') or []:
            side = entry.get('homeAway')
            if side in ('home', 'away'):
                competitors[side] = entry
        if 'home' not in competitors or 'away' not in competitors:
            continue
        home = competitors['home'].get('team') or {}
        away = competitors['away'].get('team') or {}
        home_name = home.get('displayName') or home.get('name')
        away_name = away.get('displayName') or away.get('name')
        kickoff = _kickoff(event.get('date') or competition.get('date'))
        if not home_name or not away_name or kickoff is None:
            continue
        record = {
            'id': 'espn-' + str(event['id']),
            'league': league,
            'country': country,
            'home': str(home_name),
            'away': str(away_name),
            'home_logo': team_logo(home),
            'away_logo': team_logo(away),
            'home_score': _parse_score(competitors['home'].get('score'), state),
            'away_score': _parse_score(competitors['away'].get('score'), state),
            'status': map_status(status_type, status.get('period')),
            'minute': _parse_minute(status, state),
            'kickoff': kickoff,
            'demo': False,
            'source': SOURCE,
            'espn_slug': slug,
            'events': [],
        }
        # Audit cycle 107: the scoreboard payload already ships the
        # stadium (competitions[0].venue = {fullName, address{city,
        # country}}) but it was dropped here, so stored matches carried
        # no venue and match pages lost their JSON-LD location whenever
        # the canonical store had no stadium row (sqlite mode). Same
        # dict shape as parse_summary's venue; a missing venue stays
        # missing — never invented. save_match persists the whole
        # record, so the venue reaches the stored payload and
        # _location_node renders it.
        raw_venue = competition.get('venue') or {}
        venue_name = raw_venue.get('fullName') or raw_venue.get('shortName')
        if venue_name:
            address = raw_venue.get('address') or {}
            record['venue'] = {'name': venue_name,
                               'city': address.get('city'),
                               'country': address.get('country')}
        out.append(record)
    return out


def _safe_fetch(fetch: Callable[[str, date], dict], job: tuple[str, date]):
    slug, day = job
    try:
        return fetch(slug, day), slug
    except EspnError:
        return None, slug


def fetch_fixtures(slugs: list[str], days_back: int = 3, days_forward: int = 7,
                   today: date | None = None,
                   fetch_day: Callable[[str, date], dict] | None = None) -> list[dict]:
    """Fetch a window of fixtures per league, one scoreboard day at a time.

    ESPN's scoreboard rejects multi-day ``dates=YYYYMMDD-YYYYMMDD`` range
    queries with HTTP 400 (verified 2026-11-27), so the window is fetched
    per day and deduplicated by event id. A league/day failure does not
    discard other results; only a total failure raises EspnError.
    """
    fetch = fetch_day or fetch_scoreboard
    today = today or date.today()
    days = [today + timedelta(days=offset) for offset in range(-days_back, days_forward + 1)]
    jobs = [(slug, day) for slug in slugs for day in days]
    records: dict[str, dict] = {}
    failures = 0
    # Day scoreboards are independent; fetch them concurrently so a full
    # window refresh stays within a few seconds instead of ~90 serial calls.
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = pool.map(lambda job: _safe_fetch(fetch, job), jobs)
        for payload, slug in results:
            if payload is None:
                failures += 1
                continue
            for record in parse_scoreboard(payload, slug):
                records[record['id']] = record
    if jobs and failures == len(jobs):
        raise EspnError('ESPN scoreboard fetch failed for every league/day')
    return sorted(records.values(), key=lambda m: (m['kickoff'], m['id']))


def _stat(entry: dict, name: str) -> int:
    for stat in entry.get('stats') or []:
        if stat.get('name') == name and stat.get('value') is not None:
            try:
                return int(float(stat['value']))
            except (TypeError, ValueError):
                return 0
    return 0


def parse_standings(payload: dict, slug: str | None = None) -> list[dict]:
    """Parse ESPN standings into the /api/stats/standings item shape."""
    groups: list[dict] = []
    if isinstance(payload.get('standings'), dict):
        groups.append(payload['standings'])
    for child in payload.get('children') or []:
        if isinstance(child, dict) and isinstance(child.get('standings'), dict):
            groups.append(child['standings'])
    rows: list[dict] = []
    for group in groups:
        for entry in group.get('entries') or []:
            team = entry.get('team') or {}
            name = team.get('displayName') or team.get('name')
            if not name:
                continue
            rows.append({
                'team_id': 'team:' + str(name).lower().replace(' ', '-'),
                'team': str(name),
                'played': _stat(entry, 'gamesPlayed'),
                'won': _stat(entry, 'wins'),
                'drawn': _stat(entry, 'ties'),
                'lost': _stat(entry, 'losses'),
                'gf': _stat(entry, 'pointsFor'),
                'ga': _stat(entry, 'pointsAgainst'),
                'gd': _stat(entry, 'pointDifferential'),
                'points': _stat(entry, 'points'),
            })
    rows.sort(key=lambda x: (-x['points'], -x['gd'], -x['gf'], x['team'].casefold()))
    return rows


# ---------------------------------------------------------------------------
# Iteration 49: match summary (timeline, team statistics, lineups, venue)
# and league news.
#
# Summary schema verified live on 2026-11-27 against event 401879233
# (Manchester City 1-1 Fulham, eng.1). The payload carries:
#   keyEvents[]   - timeline entries {id, type{type}, text, shortText,
#                   period, clock{value seconds, displayValue}, scoringPlay,
#                   team{displayName}, participants[{athlete{displayName}}]}
#   boxscore.teams[] - {team, statistics[{name, label, displayValue}]}
#                   (possessionPct, totalShots, shotsOnTarget, wonCorners,
#                   foulsCommitted, offsides, saves, passes, tackles, ...)
#   rosters[]     - {homeAway, formation, roster[{starter, jersey,
#                   athlete{displayName}, position{abbreviation}, subbedIn,
#                   subbedOut}]}
#   gameInfo      - {venue{fullName, address{city, country}}, attendance}
#                   (attendance was 0 for the verified match: treated as
#                   not supplied, never reported as a real crowd figure)
#   header.competitions[0].details - scoring plays only; used as the goal
#                   fallback when keyEvents is absent.
# ESPN does NOT provide shot coordinates or player ratings in this
# payload; those centre fields stay unavailable rather than inferred.
# ---------------------------------------------------------------------------

def summary_url(slug: str, event_id: str) -> str:
    return (f'{SCOREBOARD_BASE}/{urllib.parse.quote(slug)}/summary'
            f'?event={urllib.parse.quote(str(event_id))}')


def fetch_summary(slug: str, event_id: str) -> dict:
    payload = _fetch_json(summary_url(slug, event_id))
    if not isinstance(payload, dict):
        raise EspnError('ESPN summary payload is not an object')
    return payload


def news_url(slug: str, limit: int = 10) -> str:
    return f'{SCOREBOARD_BASE}/{urllib.parse.quote(slug)}/news?limit={int(limit)}'


def fetch_news(slug: str, limit: int = 10) -> dict:
    payload = _fetch_json(news_url(slug, limit))
    if not isinstance(payload, dict):
        raise EspnError('ESPN news payload is not an object')
    return payload


def _event_minute(clock: dict) -> int | None:
    """Minute for a summary clock: ESPN's displayValue ('16'', "45'+2'")
    is authoritative; fall back to rounding the seconds value up."""
    display = str(clock.get('displayValue') or '')
    match = re.match(r"\s*(\d+)", display)
    if match:
        return int(match.group(1))
    value = clock.get('value')
    if isinstance(value, (int, float)) and value > 0:
        return -(-int(value) // 60)  # ceil for whole seconds
    return None


def _map_summary_event_type(raw: str) -> str | None:
    """Map an ESPN keyEvent type to the platform event vocabulary.

    Period markers (kickoff, halftime, start-2nd-half, end-of-period...)
    and unrecognised types return None: they are not timeline events.
    """
    kind = str(raw or '').strip().lower()
    if kind == 'own-goal':
        return 'own_goal'
    if 'penalty' in kind and ('miss' in kind or 'saved' in kind):
        return 'penalty_missed'
    # ESPN penalty goals arrive as 'penalty-goal' or 'penalty---scored'
    # (the latter verified live, event 401915298, Perisic 32').
    if 'penalty' in kind and ('goal' in kind or 'scored' in kind):
        return 'penalty_goal'
    if kind.startswith('goal'):
        return 'goal'
    if kind == 'yellow-card':
        return 'yellow_card'
    if 'red-card' in kind:
        return 'red_card'
    if kind == 'substitution':
        return 'substitution'
    return None


def _participant_names(entry: dict) -> list[str]:
    names: list[str] = []
    for participant in entry.get('participants') or []:
        athlete = participant.get('athlete') or {}
        name = athlete.get('displayName') or athlete.get('shortName')
        if name:
            names.append(str(name))
    return names


def _summary_event(entry: dict, match_id: str, fallback_type: str | None = None) -> dict | None:
    raw_type = str((entry.get('type') or {}).get('type') or '')
    mapped = _map_summary_event_type(raw_type) or fallback_type
    if mapped is None:
        return None
    names = _participant_names(entry)
    event = {
        'id': 'espn-ev-' + str(entry.get('id') or f'{match_id}-{raw_type}'),
        'match_id': match_id,
        'minute': _event_minute(entry.get('clock') or {}),
        'type': mapped,
        'detail': entry.get('shortText') or entry.get('text') or '',
        'team': (entry.get('team') or {}).get('displayName'),
        'player': names[0] if names else None,
        'source': SOURCE,
    }
    if mapped in ('goal', 'penalty_goal', 'own_goal') and len(names) > 1:
        event['assist'] = names[1]
    if mapped == 'substitution':
        if names:
            event['player_on'] = names[0]
        if len(names) > 1:
            event['player_off'] = names[1]
    return event


def parse_summary(payload: dict, slug: str, event_id: str) -> dict:
    """Parse an ESPN summary payload into centre enrichment parts.

    Returns {match_id, events, statistics, lineups, venue, attendance,
    source}; anything ESPN did not supply stays empty/None.
    """
    match_id = 'espn-' + str(event_id)
    events: list[dict] = []
    for entry in payload.get('keyEvents') or []:
        if isinstance(entry, dict):
            parsed = _summary_event(entry, match_id)
            if parsed is not None:
                events.append(parsed)
    if not events:
        # Fallback: header scoring plays carry goals (and only goals).
        competitions = (payload.get('header') or {}).get('competitions') or []
        details = competitions[0].get('details') if competitions else []
        for entry in details or []:
            if isinstance(entry, dict) and entry.get('scoringPlay'):
                parsed = _summary_event(entry, match_id, fallback_type='goal')
                if parsed is not None:
                    events.append(parsed)
    events.sort(key=lambda e: (e.get('minute') is None,
                               e.get('minute') if e.get('minute') is not None else 10 ** 6,
                               str(e.get('id', ''))))
    statistics: list[dict] = []
    for entry in (payload.get('boxscore') or {}).get('teams') or []:
        if not isinstance(entry, dict):
            continue
        stats = []
        for stat in entry.get('statistics') or []:
            if stat.get('displayValue') is None:
                continue
            stats.append({'type': stat.get('label') or stat.get('name') or '',
                          'value': stat.get('displayValue'),
                          'name': stat.get('name')})
        if stats:
            statistics.append({'team': (entry.get('team') or {}).get('displayName'),
                               'statistics': stats, 'source': SOURCE})
    lineups: list[dict] = []
    for entry in payload.get('rosters') or []:
        if not isinstance(entry, dict):
            continue
        players = []
        for person in entry.get('roster') or []:
            athlete = person.get('athlete') or {}
            position = person.get('position') or {}
            players.append({'number': person.get('jersey'),
                            'name': athlete.get('displayName') or athlete.get('shortName'),
                            'position': position.get('abbreviation') or position.get('displayName'),
                            'starter': bool(person.get('starter')),
                            'subbed_in': bool(person.get('subbedIn')),
                            'subbed_out': bool(person.get('subbedOut'))})
        if players or entry.get('formation'):
            lineups.append({'team': (entry.get('team') or {}).get('displayName'),
                            'formation': entry.get('formation'),
                            'players': players, 'source': SOURCE})
    venue = None
    attendance = None
    game_info = payload.get('gameInfo') or {}
    raw_venue = game_info.get('venue') or {}
    if raw_venue.get('fullName') or raw_venue.get('shortName'):
        address = raw_venue.get('address') or {}
        venue = {'name': raw_venue.get('fullName') or raw_venue.get('shortName'),
                 'city': address.get('city'), 'country': address.get('country')}
    raw_attendance = game_info.get('attendance')
    if isinstance(raw_attendance, (int, float)) and raw_attendance > 0:
        attendance = int(raw_attendance)
    return {'match_id': match_id, 'events': events, 'statistics': statistics,
            'lineups': lineups, 'venue': venue, 'attendance': attendance,
            'source': SOURCE}


def parse_news(payload: dict, slug: str, limit: int = 10) -> list[dict]:
    """Parse an ESPN league-news payload into platform news items."""
    league, _country = LEAGUES.get(slug, (slug, ''))
    items: list[dict] = []
    for article in payload.get('articles') or []:
        if not isinstance(article, dict):
            continue
        headline = article.get('headline')
        if not headline:
            continue
        link = ((article.get('links') or {}).get('web') or {}).get('href')
        image = None
        for candidate in article.get('images') or []:
            if isinstance(candidate, dict) and candidate.get('url'):
                image = candidate['url']
                break
        items.append({'headline': str(headline),
                      'description': article.get('description') or '',
                      'published': article.get('published') or article.get('lastModified'),
                      'link': link, 'image': image,
                      'league': league, 'league_slug': slug, 'source': SOURCE})
        if len(items) >= limit:
            break
    return items
