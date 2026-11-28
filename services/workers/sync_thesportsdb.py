#!/usr/bin/env python3
"""Sync TheSportsDB club metadata + squads into the canonical store.

TheSportsDB owns metadata only (badges, stadiums, formed year, aliases,
squad lists, player bios) — never scores. For every team in the primary
store (or the --teams list) this script:

* stores/updates the canonical team entity under the team's EXISTING
  primary id (e.g. ``team:arsenal``) with the metadata as attributes
  and a ``thesportsdb`` source record — the team hub reads it from
  there, and the primary ``teams.logo`` is filled when empty;
* stores each squad player as a canonical player entity whose
  attributes carry the team name, position, nationality and birth
  date, so the club hub can list the roster with provenance.

Idempotent: entities and source records are upserted by stable ids, so
re-running changes nothing structurally and creates no duplicates.
Free-tier courtesy: requests are sequential with a small delay.
"""
import argparse, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Append, do not prepend: services/api/http/ must not shadow stdlib http.
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.persistence import CanonicalStore
from services.api.providers import thesportsdb


def sync_team(store: CanonicalStore, team_id: str, team_name: str,
              connect=None) -> dict:
    meta = thesportsdb.fetch_team(team_name)
    if meta is None:
        return {'team': team_name, 'status': 'not_found', 'players': 0}
    store.ensure_entity('team', meta['name'], {
        'badge': meta['badge'], 'venue': meta['venue'],
        'venue_location': meta['venue_location'],
        'formed_year': meta['formed_year'], 'aliases': meta['aliases'],
        'thesportsdb_id': meta['thesportsdb_id'], 'espn_id': meta['espn_id'],
        'source': 'thesportsdb'}, entity_id=team_id)
    store.record_source('thesportsdb', 'team', meta['thesportsdb_id'] or team_name,
                        meta, canonical_entity_id=team_id)
    if connect is not None and meta.get('badge'):
        with connect() as c:
            c.execute('UPDATE teams SET logo=? WHERE id=? AND (logo IS NULL OR logo=\'\')',
                      (meta['badge'], team_id))
    players = []
    if meta['thesportsdb_id']:
        time.sleep(0.35)  # free-tier courtesy
        players = thesportsdb.fetch_squad(meta['thesportsdb_id'])
    for player in players:
        pid = f"player:thesportsdb:{player['thesportsdb_id']}" if player['thesportsdb_id'] \
            else 'player:' + str(player['name']).strip().lower().replace(' ', '-')
        store.ensure_entity('player', player['name'], {
            'team': team_name, 'position': player['position'],
            'nationality': player['nationality'],
            'date_of_birth': player['date_of_birth'], 'photo': player['photo'],
            'thesportsdb_id': player['thesportsdb_id'],
            'source': 'thesportsdb'}, entity_id=pid)
        store.record_source('thesportsdb', 'player',
                            player['thesportsdb_id'] or player['name'],
                            player, canonical_entity_id=pid)
    return {'team': team_name, 'status': 'succeeded', 'players': len(players),
            'aliases': len(meta['aliases']), 'venue': meta['venue']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=os.getenv('DATABASE_PATH', str(ROOT / 'database' / 'kooora.db')))
    parser.add_argument('--canonical-database', default=os.getenv('CANONICAL_DATABASE_PATH', str(ROOT / 'database' / 'canonical.db')))
    parser.add_argument('--teams', default='', help='comma-separated team names (default: every team in the primary store)')
    parser.add_argument('--limit', type=int, default=0, help='max teams to sync (0 = all)')
    args = parser.parse_args()

    os.environ['DATABASE_PATH'] = str(args.database)
    os.environ['CANONICAL_DATABASE_PATH'] = str(args.canonical_database)
    import server

    server.init_db()
    if args.teams:
        wanted = [t.strip() for t in args.teams.split(',') if t.strip()]
        with server.connect() as c:
            rows = [dict(r) for r in c.execute('SELECT id, name FROM teams ORDER BY name')]
        targets = [r for r in rows if r['name'] in wanted]
        missing = [t for t in wanted if t not in {r['name'] for r in rows}]
        for name in missing:
            targets.append({'id': 'team:' + name.lower().replace(' ', '-'), 'name': name})
    else:
        with server.connect() as c:
            targets = [dict(r) for r in c.execute('SELECT id, name FROM teams ORDER BY name')]
    if args.limit:
        targets = targets[:args.limit]

    store = CanonicalStore(Path(args.canonical_database))
    results = []
    for i, target in enumerate(targets):
        if i:
            time.sleep(0.35)
        try:
            results.append(sync_team(store, target['id'], target['name'], server.connect))
        except thesportsdb.TheSportsDbError as exc:
            results.append({'team': target['name'], 'status': 'failed', 'error': str(exc)})
    report = {'source': 'thesportsdb', 'teams': len(results),
              'succeeded': sum(1 for r in results if r['status'] == 'succeeded'),
              'players': sum(r.get('players', 0) for r in results),
              'results': results}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['succeeded'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
