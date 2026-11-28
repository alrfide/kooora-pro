#!/usr/bin/env python3
"""Sync OpenLigaDB fixtures into the primary KOOORA PRO match store.

OpenLigaDB is the independent German-football source (no key). Its
records pass through the multi-provider de-duplication layer
(services.api.sync.multi_provider): a Bundesliga match ESPN already
stored is MERGED into the existing canonical record — never duplicated
— and a re-run inserts 0 new matches. See docs/PROVIDERS.md.
"""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Append, do not prepend: services/api/http/ must not shadow stdlib http.
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.providers import openligadb
from services.api.sync.multi_provider import upsert_records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=os.getenv('DATABASE_PATH', str(ROOT / 'database' / 'kooora.db')))
    parser.add_argument('--leagues', default='bl1,bl2',
                        help='comma-separated OpenLigaDB shortcuts (bl1, bl2)')
    parser.add_argument('--season', type=int, default=int(os.getenv('OPENLIGADB_SEASON', '2026')),
                        help='season start year; full-season fetch (default 2026)')
    args = parser.parse_args()

    os.environ['DATABASE_PATH'] = str(args.database)
    import server

    slugs = [s.strip() for s in args.leagues.split(',') if s.strip()]
    records = []
    for slug in slugs:
        try:
            records.extend(openligadb.fetch_matches(slug, args.season))
        except openligadb.OpenLigaDbError as exc:
            print(json.dumps({'source': 'openligadb', 'status': 'failed',
                              'league': slug, 'error': str(exc)}, ensure_ascii=False, indent=2))
            return 2
    server.init_db()
    report = upsert_records(server.connect, server.save_match, records, 'openligadb')
    report.update({'status': 'succeeded', 'leagues': slugs, 'season': args.season,
                   'database': str(args.database)})
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"OpenLigaDB sync: {report['fetched']} fetched, {report['inserted']} inserted, "
          f"{report['merged']} merged into existing canonical records, {report['unchanged']} unchanged")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
