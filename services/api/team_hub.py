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
from typing import Any, Callable

FINISHED = {'FT', 'AET', 'PEN'}
GOAL_TYPES = {'goal', 'penalty_goal'}


def _slug(name: str) -> str:
    return str(name or '').strip().lower().replace(' ', '-')


def find_team(connect: Callable, team_ref: str):
    """Resolve a hub reference: stored team id, slug or display name."""
    ref = str(team_ref or '').strip()
    if not ref:
        return None
    candidates = [ref]
    if not ref.startswith('team:'):
        candidates.append('team:' + _slug(ref))
    candidates.append('team:' + _slug(ref.removeprefix('team:')))
    with connect() as c:
        for candidate in dict.fromkeys(candidates):
            row = c.execute('SELECT id, name, country, logo FROM teams WHERE id=?',
                            (candidate,)).fetchone()
            if row:
                return dict(row)
        row = c.execute('SELECT id, name, country, logo FROM teams WHERE LOWER(name)=LOWER(?)',
                        (ref,)).fetchone()
        return dict(row) if row else None


def _squad_from_lineups(canonical_db, team_name: str, matches_by_id: dict) -> list[dict]:
    """Players with stored appearances for this club (ESPN lineups)."""
    try:
        from services.api.persistence import CanonicalStore
        from services.api.seo_pages import build_player_index
        index = build_player_index(CanonicalStore(canonical_db), matches_by_id)
    except Exception:
        return []
    squad = [dict(slot) for slot in index.values()
             if str(slot.get('team') or '').casefold() == team_name.casefold()]
    for slot in squad:
        slot['source'] = 'espn-lineups'
        slot.pop('lastmod', None)
    squad.sort(key=lambda s: (-(s.get('appearances') or 0), str(s.get('name') or '')))
    return squad


def _canonical_players(canonical_db, team_name: str) -> list[dict]:
    """Squad/bio records stored in the canonical store (TheSportsDB)."""
    try:
        from services.api.persistence import CanonicalStore
        store = CanonicalStore(canonical_db)
        items, _total = store.search_entities('player', '', limit=500)
    except Exception:
        return []
    out = []
    for item in items:
        attrs = item.get('attributes') or {}
        if str(attrs.get('team') or '').casefold() != team_name.casefold():
            continue
        out.append({'id': item.get('id'), 'name': item.get('display_name'),
                    'position': attrs.get('position'),
                    'nationality': attrs.get('nationality'),
                    'date_of_birth': attrs.get('date_of_birth'),
                    'photo': attrs.get('photo'), 'appearances': None,
                    'source': attrs.get('source') or 'thesportsdb'})
    return out


def _team_metadata(canonical_db, team_id: str) -> dict | None:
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
    return {'badge': attrs.get('badge'), 'venue': attrs.get('venue'),
            'venue_location': attrs.get('venue_location'),
            'formed_year': attrs.get('formed_year'),
            'aliases': attrs.get('aliases') or [],
            'sources': [s.get('source') for s in entity.get('sources', [])]}


def build_team_hub(connect: Callable, canonical_db, team_ref: str,
                   *, now: float | None = None) -> dict | None:
    team = find_team(connect, team_ref)
    if team is None:
        return None
    team_id, team_name = team['id'], team['name']
    with connect() as c:
        rows = [dict(r) for r in c.execute(
            '''SELECT m.id, m.kickoff, m.status, m.minute, m.home_score,
                      m.away_score, m.source, m.payload,
                      ht.name AS home, at.name AS away, l.name AS league
               FROM matches m
               JOIN teams ht ON ht.id = m.home_id
               JOIN teams at ON at.id = m.away_id
               LEFT JOIN leagues l ON l.id = m.league_id
               WHERE m.home_id = ? OR m.away_id = ?
               ORDER BY m.kickoff''', (team_id, team_id))]
        event_rows = [dict(r) for r in c.execute(
            'SELECT player, type, COUNT(*) AS n FROM events WHERE team = ? '
            'GROUP BY player, type', (team_name,))]
    matches_by_id: dict[str, dict] = {}
    fixtures, results = [], []
    stats = {'played': 0, 'won': 0, 'drawn': 0, 'lost': 0,
             'goals_for': 0, 'goals_against': 0, 'points': 0}
    form: list[str] = []
    for row in rows:
        try:
            payload = json.loads(row.pop('payload') or '{}')
        except ValueError:
            payload = {}
        matches_by_id[row['id']] = payload
        row['demo'] = bool(payload.get('demo'))
        is_home = payload.get('home') == team_name or row['home'] == team_name
        if row['status'] in FINISHED and row['home_score'] is not None:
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
    squad = _squad_from_lineups(canonical_db, team_name, matches_by_id)
    known = {re.sub(r'\s+', ' ', str(s.get('name') or '').strip().casefold()) for s in squad}
    for extra in _canonical_players(canonical_db, team_name):
        key = re.sub(r'\s+', ' ', str(extra.get('name') or '').strip().casefold())
        if key and key not in known:
            squad.append(extra)
            known.add(key)
    metadata = _team_metadata(canonical_db, team_id)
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
        'stats_scope': f'Computed from {stats["played"]} stored finished matches only.',
        'top_scorers': top_scorers,
        'sources': sorted({r['source'] for r in rows} | ({'thesportsdb'} if metadata else set())),
        'generated_at': int(now if now is not None else time.time()),
    }
