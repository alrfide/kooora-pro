#!/usr/bin/env python3
"""Phase 10: social launch pack — ready-to-post Arabic texts.

Prints per-league Arabic posts (match-day, result, top-rated player,
standings, standings movement) filled exclusively from stored data.
This script only GENERATES text: it never posts anywhere (the platform
has no social accounts yet — see docs/LAUNCH.md).
"""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# Append, do not prepend: services/api/http/ must not shadow stdlib http.
sys.path.append(str(ROOT / 'services' / 'api'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, default=5, help='biggest recent matches to feature')
    parser.add_argument('--json', action='store_true', help='emit JSON instead of text')
    parser.add_argument('--database', default=os.getenv('DATABASE_PATH', str(ROOT / 'database' / 'kooora.db')),
                        help='primary store (default: DATABASE_PATH or database/kooora.db)')
    parser.add_argument('--canonical', default=os.getenv('CANONICAL_DATABASE_PATH', str(ROOT / 'database' / 'canonical.db')),
                        help='canonical store (default: CANONICAL_DATABASE_PATH or database/canonical.db)')
    args = parser.parse_args()

    os.environ['DATABASE_PATH'] = str(args.database)
    os.environ['CANONICAL_DATABASE_PATH'] = str(args.canonical)
    import server
    from services.api.persistence import CanonicalStore
    from services.api import seo_pages, newsroom, social
    from services.api import ratings as ratings_module

    server.init_db()
    store = CanonicalStore(Path(args.canonical))
    with server.connect() as c:
        matches = seo_pages.load_matches(c)
    matches_by_id = {str(m.get('id')): m for m in matches}
    events_by_match = newsroom.events_by_fixture(store)
    season = ratings_module.season_ratings(store, matches_by_id, limit=20)
    pack = social.build_pack(matches, events_by_match, season, limit=max(1, args.limit))
    counts = {key: len(value) for key, value in pack.items()}
    if args.json:
        print(json.dumps({'pack': pack, 'counts': counts}, ensure_ascii=False, indent=2))
        return 0
    titles = {'matchday_posts': 'MATCHDAY', 'result_posts': 'RESULTS',
              'top_player_posts': 'TOP-RATED PLAYERS', 'standings_posts': 'STANDINGS',
              'movement_posts': 'STANDINGS MOVEMENT'}
    for key in ('matchday_posts', 'result_posts', 'top_player_posts',
                'standings_posts', 'movement_posts'):
        items = pack.get(key) or []
        if not items:
            continue
        print('=' * 60)
        print(titles[key])
        for text in items:
            print('-' * 60)
            print(text)
    print('=' * 60)
    print('Counts:', json.dumps(counts, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
