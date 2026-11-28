#!/usr/bin/env python3
"""Validate a primary KOOORA PRO store: duplicate scan + provenance.

Used by the GitHub Actions validation/sync-history workflows and safe
to run locally at any time (read-only). Checks, over every stored
match payload:

* **Zero canonical duplicates** — no two stored matches may share a
  canonical match key (services.api.providers.identity.match_key).
  Any duplicate is a hard failure (exit 1).
* **Provenance presence** — every non-demo match should carry its
  ``sources`` map (stamped at insert by the dedup upsert). Missing
  provenance is reported as a warning count, not a failure: legacy
  rows predate the stamping.

Prints a JSON report; exit code 0 = valid, 1 = duplicates found,
2 = store unreadable.
"""
import argparse, json, sqlite3, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Append, do not prepend: services/api/http/ must not shadow stdlib http.
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.providers.identity import match_key


def validate(database: str) -> dict:
    try:
        conn = sqlite3.connect(f'file:{Path(database).as_posix()}?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        rows = conn.execute('SELECT payload FROM matches').fetchall()
    except sqlite3.Error as exc:
        return {'database': database, 'status': 'unreadable', 'error': str(exc)}
    keys: Counter = Counter()
    total = non_demo = missing_provenance = 0
    sources: Counter = Counter()
    for row in rows:
        try:
            payload = json.loads(row['payload'])
        except (TypeError, ValueError):
            continue
        if not isinstance(payload, dict) or not payload.get('home') or not payload.get('away'):
            continue
        total += 1
        keys[match_key(payload)] += 1
        if not payload.get('demo'):
            non_demo += 1
            if not payload.get('sources'):
                missing_provenance += 1
            for src in (payload.get('sources') or {payload.get('source'): 1}):
                if src:
                    sources[src] += 1
    duplicates = {k: n for k, n in keys.items() if n > 1}
    return {'database': database,
            'status': 'invalid' if duplicates else 'valid',
            'matches': total, 'non_demo_matches': non_demo,
            'duplicate_keys': len(duplicates),
            'duplicate_examples': dict(list(duplicates.items())[:10]),
            'matches_missing_provenance': missing_provenance,
            'matches_by_source': dict(sources.most_common())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=str(ROOT / 'database' / 'kooora.db'))
    args = parser.parse_args()
    report = validate(args.database)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report['status'] == 'unreadable':
        return 2
    return 1 if report['status'] == 'invalid' else 0


if __name__ == '__main__':
    raise SystemExit(main())
