#!/usr/bin/env python3
"""Import OpenFootball football.json seasons into the primary store.

football.json is the CC0 historical backbone (Phase 2): complete past
seasons for the major leagues, fetched as static files from GitHub —
no key, no rate limit, commercial use allowed under CC0-1.0. Records
pass through the multi-provider de-duplication layer
(services.api.sync.multi_provider): a fixture a live provider already
stored is MERGED into the canonical record, and re-running the whole
import inserts 0 records (idempotent — proven by the test suite and
by services/workers/validate_data.py duplicate scans).

Defaults are deliberately bounded: the five leagues that map 1:1 onto
the platform's ESPN top-5 (en.1, es.1, it.1, de.1, fr.1) for seasons
2022-23 .. 2025-26 (~5,800 matches). Widen with --seasons/--leagues
(archive coverage runs back to 2010-11; see football_json.LEAGUES).
"""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Append, do not prepend: services/api/http/ must not shadow stdlib http.
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.providers import football_json
from services.api.sync.multi_provider import upsert_records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=os.getenv('DATABASE_PATH', str(ROOT / 'database' / 'kooora.db')))
    parser.add_argument('--seasons', default=','.join(football_json.DEFAULT_SEASONS),
                        help='comma-separated season dirs, e.g. 2023-24,2024-25')
    parser.add_argument('--leagues', default=','.join(football_json.DEFAULT_LEAGUES),
                        help='comma-separated football.json file codes, e.g. en.1,de.1')
    args = parser.parse_args()

    os.environ['DATABASE_PATH'] = str(args.database)
    import server

    seasons = [s.strip() for s in args.seasons.split(',') if s.strip()]
    codes = [c.strip() for c in args.leagues.split(',') if c.strip()]
    server.init_db()
    per_file = []
    failures = 0
    totals = {'fetched': 0, 'inserted': 0, 'merged': 0, 'unchanged': 0}
    for season in seasons:
        season_records = []
        for code in codes:
            try:
                records = football_json.fetch_matches(season, code)
            except football_json.FootballJsonError as exc:
                failures += 1
                per_file.append({'season': season, 'league': code,
                                 'status': 'failed', 'error': str(exc)})
                continue
            per_file.append({'season': season, 'league': code, 'status': 'fetched',
                             'fetched': len(records)})
            season_records.extend(records)
        # ONE upsert PER SEASON (revised 2026-12-06). upsert_records
        # opens a single transaction for its whole batch, so the old
        # single call for all four seasons held ~5,800 matches in one
        # transaction against the Supabase Nano store: nothing became
        # visible until the final commit (an hour-plus in), the site's
        # boot DDL queued behind its locks (deploy dep-dcabvmbrjlhs739f3hr0
        # update_failed), and any late failure would roll the entire
        # import back. Per-season calls keep the dedup contract — the
        # index is rebuilt from the store on every call — while each
        # season commits independently: progress lands as it completes
        # and a failure keeps the seasons already imported. The older
        # per-FILE split stays rejected: it made the import
        # O(files x store), and that CPU saturation starved the free
        # instance's health check until Render restarted it and wiped
        # the store (Phases 2+3 gap fix).
        outcome = upsert_records(server.connect, server.save_match,
                                 season_records, 'football-json')
        for key in totals:
            totals[key] += outcome[key]
    report = {'source': 'football-json', 'status': 'succeeded' if not failures else 'partial',
              'seasons': seasons, 'leagues': codes, 'files': per_file,
              'failures': failures, 'database': str(args.database), **totals}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"football.json import: {totals['fetched']} fetched, {totals['inserted']} inserted, "
          f"{totals['merged']} merged into existing canonical records, "
          f"{totals['unchanged']} unchanged, {failures} file failures")
    return 0 if not failures else 2


if __name__ == '__main__':
    raise SystemExit(main())
