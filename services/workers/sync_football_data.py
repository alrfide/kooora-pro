#!/usr/bin/env python3
"""Sync football-data.org fixtures into the primary store (CONDITIONAL).

The adapter ships DISABLED (Phase 1 audit §B.1): football-data.org
needs a free registered token that only the account owner can create.
While FOOTBALL_DATA_TOKEN is unset this script makes NO network calls,
prints a ``disabled`` report and exits 0 — it is safe to wire into
schedules today and it activates the day the token is configured.

When enabled, fetched records pass through the multi-provider
de-duplication layer like every other source. Free-tier budget: the
documented limit is 10 calls/min; one run costs one call per
competition (10 by default), far inside the budget.
"""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Append, do not prepend: services/api/http/ must not shadow stdlib http.
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.providers import football_data
from services.api.sync.multi_provider import upsert_records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=os.getenv('DATABASE_PATH', str(ROOT / 'database' / 'kooora.db')))
    parser.add_argument('--competitions', default=','.join(football_data.DEFAULT_COMPETITIONS),
                        help='comma-separated football-data.org competition codes')
    args = parser.parse_args()

    if not football_data.enabled():
        print(json.dumps({'source': 'football-data', 'status': 'disabled',
                          'reason': 'FOOTBALL_DATA_TOKEN is not set; no requests were made. '
                                    'The owner registers a free token at football-data.org '
                                    'to activate this cross-check source.'},
                         ensure_ascii=False, indent=2))
        return 0

    os.environ['DATABASE_PATH'] = str(args.database)
    import server

    codes = [c.strip() for c in args.competitions.split(',') if c.strip()]
    server.init_db()
    records, failures = [], 0
    for code in codes:
        try:
            records.extend(football_data.fetch_matches(code))
        except football_data.FootballDataError as exc:
            failures += 1
            print(json.dumps({'source': 'football-data', 'status': 'failed',
                              'competition': code, 'error': str(exc)}, ensure_ascii=False, indent=2))
    report = upsert_records(server.connect, server.save_match, records, 'football-data')
    report.update({'status': 'succeeded' if not failures else 'partial',
                   'competitions': codes, 'failures': failures,
                   'database': str(args.database)})
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not failures else 2


if __name__ == '__main__':
    raise SystemExit(main())
