#!/usr/bin/env python3
"""Phase 2: persist ESPN per-player data for finished matches.

For every stored ESPN match with a final status (FT/AET/PEN) that does
not yet have persisted lineups, fetch the ESPN summary once and persist
its events, lineups and team statistics through
services.api.player_data.persist_summary. Idempotent: matches already
covered are skipped, and re-persisting a summary reports "unchanged".

In-progress and scheduled matches are deliberately skipped: their
summaries are still changing, and the live match centre overlays them
on demand instead. Run services/workers/sync_espn.py first so the fixture store
is current.
"""
import argparse, json, os, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Append, do not prepend: services/api/http/ must not shadow stdlib http.
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.providers import espn
from services.api.persistence import CanonicalStore
from services.api import player_data

FINAL = ('FT', 'AET', 'PEN')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=os.getenv('DATABASE_PATH', str(ROOT / 'database' / 'kooora.db')),
                        help='primary SQLite store (default: DATABASE_PATH or database/kooora.db)')
    parser.add_argument('--canonical', default=os.getenv('CANONICAL_DATABASE_PATH', str(ROOT / 'database' / 'canonical.db')),
                        help='canonical store (default: CANONICAL_DATABASE_PATH or database/canonical.db)')
    parser.add_argument('--limit', type=int, default=0, help='max matches to enrich this run (0 = all)')
    args = parser.parse_args()

    os.environ['DATABASE_PATH'] = str(args.database)
    os.environ['CANONICAL_DATABASE_PATH'] = str(args.canonical)
    import server

    server.init_db()
    store = CanonicalStore(Path(args.canonical))
    covered = {str(r['payload'].get('fixture_id') or '')
               for r in store.source_records('espn', 'lineup')}
    with server.connect() as c:
        # Parameterized LIKE: a literal 'espn-%' inside the SQL string
        # crashes psycopg on Postgres ("only '%s', '%b', '%t' are allowed
        # as placeholders, got '%'") — the bare % is parsed as a
        # placeholder. SQLite tolerates it, so this only ever failed in
        # the Actions persistent-store step (run 46233423083).
        rows = [dict(r) for r in c.execute(
            "SELECT id,payload FROM matches WHERE id LIKE ? AND status IN ('FT','AET','PEN')"
            ' ORDER BY kickoff', ('espn-%',))]
    pending = []
    for row in rows:
        if row['id'] in covered:
            continue
        payload = json.loads(row['payload'])
        slug = payload.get('espn_slug') or espn.resolve_league(payload.get('league'))
        if slug:
            pending.append((row['id'], slug, row['id'][len('espn-'):]))
    if args.limit:
        pending = pending[:args.limit]

    def fetch(job):
        match_id, slug, event_id = job
        try:
            return match_id, espn.parse_summary(espn.fetch_summary(slug, event_id), slug, event_id)
        except Exception as exc:
            return match_id, exc

    fetched = failed = 0
    totals = {}
    with server.connect() as c:
        with ThreadPoolExecutor(max_workers=8) as pool:
            for match_id, result in pool.map(fetch, pending):
                if isinstance(result, Exception):
                    failed += 1
                    print(f'  summary failed for {match_id}: {type(result).__name__}')
                    continue
                fetched += 1
                for key, n in player_data.persist_summary(store, c, match_id, result).items():
                    totals[key] = totals.get(key, 0) + n
    covered_after = {str(r['payload'].get('fixture_id') or '')
                     for r in store.source_records('espn', 'lineup')}
    players = {str(p.get('name')) for r in store.source_records('espn', 'lineup')
               for p in (r['payload'].get('players') or [])
               if isinstance(p, dict) and p.get('name')}
    report = {'source': 'espn', 'kind': 'player-data',
              'finished_matches': len(rows),
              'already_covered': len(rows) - len(pending) - (0 if not args.limit else 0),
              'attempted': len(pending), 'enriched': fetched, 'failed': failed,
              'coverage_after': f"{len(covered_after & {r['id'] for r in rows})}/{len(rows)}",
              'distinct_players': len(players), 'persist': totals,
              'database': str(args.database), 'canonical': str(args.canonical)}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Player data: {fetched} enriched, {failed} failed, coverage "
          f"{report['coverage_after']} finished matches, {len(players)} distinct players")
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
