#!/usr/bin/env python3
"""Phase 10: daily newsroom pipeline — Arabic match-report drafts.

Generates a verified draft report for every finished match of a given
day that does not already have one, from stored data only (canonical
events/lineups/statistics + Phase 3 ratings). Reports are created as
DRAFTS: a human editor/admin reviews and publishes them from the admin
panel. Nothing is ever auto-published by this script.

Idempotent: editorial_reports.match_id is UNIQUE, so re-running the
same day creates zero duplicates (reported as "existing").

Scheduling (cron, daily at 01:30 server time):
  30 1 * * *  cd /opt/kooora-pro && python3 services/workers/generate_daily_reports.py >> logs/newsroom.log 2>&1

Scheduling (systemd timer):
  [Timer] OnCalendar=*-*-* 01:30:00, ExecStart=/usr/bin/python3
  /opt/kooora-pro/services/workers/generate_daily_reports.py
"""
import argparse, json, os, sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Append, do not prepend: services/api/http/ must not shadow stdlib http.
sys.path.append(str(ROOT / 'services' / 'api'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date', default='', help='YYYY-MM-DD (default: yesterday)')
    parser.add_argument('--days-back', type=int, default=1,
                        help='generate for the last N days including --date (default 1)')
    parser.add_argument('--actor', default='daily-pipeline',
                        help='editorial actor recorded on generated drafts')
    parser.add_argument('--database', default=os.getenv('DATABASE_PATH', str(ROOT / 'database' / 'kooora.db')),
                        help='primary store (default: DATABASE_PATH or database/kooora.db)')
    parser.add_argument('--canonical', default=os.getenv('CANONICAL_DATABASE_PATH', str(ROOT / 'database' / 'canonical.db')),
                        help='canonical store (default: CANONICAL_DATABASE_PATH or database/canonical.db)')
    args = parser.parse_args()

    os.environ['DATABASE_PATH'] = str(args.database)
    os.environ['CANONICAL_DATABASE_PATH'] = str(args.canonical)
    import server
    from services.api.persistence import CanonicalStore
    from services.api import seo_pages, newsroom

    server.init_db()
    store = CanonicalStore(Path(args.canonical))
    with server.connect() as c:
        matches_by_id = {str(m.get('id')): m for m in seo_pages.load_matches(c)}
        if args.date:
            try:
                base_day = date.fromisoformat(args.date)
            except ValueError:
                print(json.dumps({'error': '--date must use YYYY-MM-DD format'}, ensure_ascii=False))
                return 2
        else:
            base_day = date.today() - timedelta(days=1)
        days = []
        for offset in range(max(1, args.days_back)):
            day = (base_day - timedelta(days=offset)).isoformat()
            result = newsroom.generate_for_date(c, store, matches_by_id, day, args.actor)
            days.append(result)
            print(json.dumps(result, ensure_ascii=False))
    totals = {key: sum(d[key] for d in days)
              for key in ('finished_matches', 'created', 'existing', 'skipped', 'verified')}
    print(json.dumps({'days': len(days), 'totals': totals,
                      'note': 'Drafts only — publishing stays a human editorial action (admin panel, admin/editor role).'},
                     ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
