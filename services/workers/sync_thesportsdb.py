#!/usr/bin/env python3
"""Sync TheSportsDB club metadata + squads into the canonical store.

TheSportsDB owns metadata only (badges, stadiums, formed year, aliases,
squad lists, player bios) — never scores. Syncing is CLUB-level:

* Primary team rows are grouped by canonical team_key, so spelling
  variants of one club ("Inter" / "Internazionale" / "Inter Milan")
  cost a single sync. Spellings are tried in row order until
  thesportsdb.fetch_team returns an identity-verified match (the
  provider refuses namesakes — searching "Inter" yields only CF
  Intercity, which is never filed as Inter). The team entity is
  stored under the FIRST variant's primary id; players are filed
  under the spelling that resolved, whose team_key is the club key
  the hub matches on.
* Clubs are ordered by primary-store match appearances (home + away)
  descending, so a free-key run that degrades partway still lands the
  biggest clubs first instead of re-burning quota alphabetically.
* Skip-existing: a club already covered in the canonical store (a
  team entity exists for one of its variant ids AND players are
  stored under its key) is skipped with NO API calls, so the weekly
  run spends its quota only on uncovered clubs. --force overrides;
  an explicit --teams list always syncs (it is a deliberate request).

For every synced club this stores/updates the canonical team entity
with the metadata as attributes and a ``thesportsdb`` source record —
the team hub reads it from there, and the primary ``teams.logo`` is
filled when empty — plus each squad player as a canonical player
entity whose attributes carry the team name, position, nationality
and birth date, so the club hub can list the roster with provenance.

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
from services.api.providers.identity import team_key


def group_clubs(rows: list[dict], counts: dict) -> list[dict]:
    """Group primary team rows into clubs by canonical team_key.

    ``rows`` keep their listed order inside each club (that is the
    spelling-try order); clubs are ordered by total match appearances
    (``counts`` maps primary team id -> appearances) descending, with
    first-appearance order breaking ties.
    """
    clubs: list[dict] = []
    by_key: dict[str, dict] = {}
    for row in rows:
        key = team_key(row['name'])
        club = by_key.get(key)
        if club is None:
            club = by_key[key] = {'key': key, 'variants': [], 'count': 0}
            clubs.append(club)
        club['variants'].append(row)
        club['count'] += int(counts.get(row['id'], 0) or 0)
    clubs.sort(key=lambda club: -club['count'])
    return clubs


def _catalogue(store: CanonicalStore, entity_type: str) -> list[dict]:
    """Page a whole canonical catalogue (search clamps pages to 100)."""
    items: list[dict] = []
    offset = 0
    while True:
        page, total = store.search_entities(entity_type, '', limit=100,
                                            offset=offset)
        items.extend(page)
        offset += len(page)
        if not page or offset >= total:
            break
    return items


def covered_team_keys(store: CanonicalStore) -> set:
    """Club keys that already have stored players in the canonical store."""
    keys = set()
    for item in _catalogue(store, 'player'):
        team = (item.get('attributes') or {}).get('team')
        if team:
            keys.add(team_key(team))
    return keys


def existing_team_entity_ids(store: CanonicalStore) -> set:
    """Ids of team entities already present in the canonical store."""
    return {item['id'] for item in _catalogue(store, 'team')}


def club_is_covered(club: dict, covered_keys: set, team_ids: set) -> bool:
    """Skip predicate: players stored under the club key AND a team
    entity stored under one of the club's primary variant ids."""
    return club['key'] in covered_keys and \
        any(variant['id'] in team_ids for variant in club['variants'])


def sync_team(store: CanonicalStore, team_id: str, team_name: str,
              connect=None) -> dict:
    meta = thesportsdb.fetch_team(team_name)
    if meta is None:
        return {'team': team_name, 'status': 'not_found', 'players': 0}
    store.ensure_entity('team', meta['name'], {
        'badge': meta['badge'], 'venue': meta['venue'],
        'venue_location': meta['venue_location'],
        'formed_year': meta['formed_year'], 'aliases': meta['aliases'],
        # Audit cycle 128: country/league were parsed by parse_team
        # but dropped here — /api/catalog/teams and the /api/search
        # fallback read country from the entity attributes, so every
        # canonical team showed country ''. Provider strings verbatim.
        'country': meta.get('country') or '',
        'league': meta.get('league') or '',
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


def sync_club(store: CanonicalStore, club: dict, connect=None) -> dict:
    """Sync one club, trying its spellings in order until one resolves.

    The team entity always lands under the FIRST variant's primary id;
    players are filed under the spelling that resolved. A provider
    error aborts the club (a network/throttle failure would hit every
    spelling); a verified no-match moves to the next spelling.
    """
    first = club['variants'][0]
    for variant in club['variants']:
        try:
            result = sync_team(store, first['id'], variant['name'], connect)
        except thesportsdb.TheSportsDbError as exc:
            return {'team': first['name'], 'status': 'failed', 'players': 0,
                    'error': str(exc)}
        if result['status'] == 'succeeded':
            result['team'] = first['name']
            if variant['name'] != first['name']:
                result['resolved_as'] = variant['name']
            return result
    return {'team': first['name'], 'status': 'not_found', 'players': 0}


def run_clubs(store: CanonicalStore, clubs: list[dict], limit: int = 0,
              skip_existing: bool = True, connect=None) -> dict:
    """Sync clubs in order, honouring skip-existing and the limit.

    Daily audit cycle 111: --limit counts ATTEMPTED clubs (ones
    actually synced), not positions in the appearance-ordered list. A
    small per-tick batch must keep reaching uncovered clubs after the
    biggest clubs are covered: slicing the first N would keep
    re-selecting the already-covered head of the list and sync nothing,
    forever. limit=0 means no cap (the boot first pass and the 7-day
    batch). Returns the same report dict main() used to build inline.
    """
    covered_keys = covered_team_keys(store) if skip_existing else set()
    team_ids = existing_team_entity_ids(store) if skip_existing else set()
    results = []
    attempted = 0
    for club in clubs:
        if skip_existing and club_is_covered(club, covered_keys, team_ids):
            results.append({'team': club['variants'][0]['name'],
                            'status': 'skipped_existing', 'players': 0})
            continue
        if limit and attempted >= limit:
            break
        if attempted:
            time.sleep(0.35)
        attempted += 1
        results.append(sync_club(store, club, connect))
    return {'source': 'thesportsdb', 'teams': len(results),
            'succeeded': sum(1 for r in results if r['status'] == 'succeeded'),
            'skipped': sum(1 for r in results if r['status'] == 'skipped_existing'),
            'players': sum(r.get('players', 0) for r in results),
            'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=os.getenv('DATABASE_PATH', str(ROOT / 'database' / 'kooora.db')))
    parser.add_argument('--canonical-database', default=os.getenv('CANONICAL_DATABASE_PATH', str(ROOT / 'database' / 'canonical.db')))
    parser.add_argument('--teams', default='', help='comma-separated team names (default: every club in the primary store)')
    parser.add_argument('--limit', type=int, default=0, help='max clubs to sync (0 = all)')
    parser.add_argument('--force', action='store_true', help='re-sync clubs already covered in the canonical store')
    args = parser.parse_args()

    os.environ['DATABASE_PATH'] = str(args.database)
    os.environ['CANONICAL_DATABASE_PATH'] = str(args.canonical_database)
    import server

    server.init_db()
    with server.connect() as c:
        rows = [dict(r) for r in c.execute('SELECT id, name FROM teams ORDER BY name')]
        counts = {r['tid']: r['n'] for r in c.execute(
            'SELECT tid, COUNT(*) AS n FROM ('
            'SELECT home_id AS tid FROM matches WHERE home_id IS NOT NULL '
            'UNION ALL '
            'SELECT away_id AS tid FROM matches WHERE away_id IS NOT NULL'
            ') GROUP BY tid')}
    clubs = group_clubs(rows, counts)
    if args.teams:
        wanted = [t.strip() for t in args.teams.split(',') if t.strip()]
        wanted_set = set(wanted)
        clubs = [club for club in clubs
                 if any(v['name'] in wanted_set for v in club['variants'])]
        present = {v['name'] for club in clubs for v in club['variants']}
        for name in wanted:
            if name not in present:
                clubs.append({'key': team_key(name), 'count': 0, 'variants': [
                    {'id': 'team:' + name.lower().replace(' ', '-'), 'name': name}]})
    # Cycle 111: --limit now counts attempted clubs inside run_clubs
    # (slicing here would burn the limit on already-covered clubs at
    # the head of the appearance-ordered list); no slicing here.
    store = CanonicalStore(Path(args.canonical_database))
    # Explicit --teams requests are deliberate: they always sync.
    skip_existing = not args.teams and not args.force
    report = run_clubs(store, clubs, limit=args.limit,
                       skip_existing=skip_existing, connect=server.connect)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if (report['succeeded'] or report['skipped']) else 2


if __name__ == '__main__':
    raise SystemExit(main())
