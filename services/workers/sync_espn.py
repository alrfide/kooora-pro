#!/usr/bin/env python3
"""Sync ESPN fixtures into the primary KOOORA PRO match store.

Fetches the configured leagues' scoreboards from the unofficial public
ESPN JSON API (no key required) for a window around today and upserts
them into the primary SQLite catalogue used by services/api/server.py.
Upserts are idempotent: records are keyed by their ``espn-`` match id,
and re-running the sync reports unchanged records instead of duplicating
them. ESPN is an unofficial endpoint — suitable for development/MVP; the
licensed production path remains API-Football.
"""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Append, do not prepend: services/api/http/ must not shadow stdlib http.
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.providers import espn


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=os.getenv('DATABASE_PATH', str(ROOT / 'database' / 'kooora.db')),
                        help='primary SQLite store (default: DATABASE_PATH or database/kooora.db)')
    parser.add_argument('--leagues', default='',
                        help='comma-separated ESPN slugs (default: ESPN_LEAGUES or all verified leagues)')
    parser.add_argument('--days-back', type=int, default=int(os.getenv('ESPN_DAYS_BACK', '3')))
    parser.add_argument('--days-forward', type=int, default=int(os.getenv('ESPN_DAYS_FORWARD', '7')))
    args = parser.parse_args()

    os.environ['DATABASE_PATH'] = str(args.database)
    import server  # imported after DATABASE_PATH is fixed

    slugs = [s.strip() for s in args.leagues.split(',') if s.strip()] or espn.configured_leagues()
    try:
        records = espn.fetch_fixtures(slugs, args.days_back, args.days_forward)
    except espn.EspnError as exc:
        print(json.dumps({'source': 'espn', 'status': 'failed', 'error': str(exc)}, ensure_ascii=False, indent=2))
        return 2

    server.init_db()
    # Iteration 53: ESPN records now pass through the same multi-provider
    # de-duplication layer as every other source, so an ESPN fixture that
    # another provider stored first merges into that canonical record
    # instead of duplicating it.
    from services.api.sync.multi_provider import upsert_records
    outcome = upsert_records(server.connect, server.save_match, records, 'espn')
    report = {'source': 'espn', 'status': 'succeeded', 'leagues': slugs,
              'fetched': len(records), 'inserted': outcome['inserted'],
              'updated': outcome['merged'], 'merged': outcome['merged'],
              'unchanged': outcome['unchanged'], 'database': str(args.database)}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"ESPN sync: {report['fetched']} fetched, {report['inserted']} inserted, "
          f"{report['updated']} updated, {report['unchanged']} unchanged")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
