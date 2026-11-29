"""Club-hub regression tests for the 2026-11-29 live Postgres failures.

Two defects, both reproduced locally against real PostgreSQL 16
(both backends = postgres) before being fixed:

1. Empty squads at scale. ``CanonicalStore.search_entities`` is a
   public catalogue search: it clamps each page to 100 rows ordered
   by display_name. ``_canonical_players`` asked for ``limit=500``
   and filtered that single alphabetical window by club, so once the
   canonical store held more than 100 players, every club whose
   players sort past the window returned an empty squad (live: the
   Inter hub said "No stored squad data" with ~1,100 entities
   stored and its roster records present). The hub now pages through
   the whole player catalogue.

2. Handler crash on a one-sided finished score. A stored match can
   carry a finished status with one side's score missing (provider
   records are saved score-by-score). ``build_team_hub`` guarded only
   ``home_score is not None`` and then compared ``gf > ga`` —
   ``TypeError: '>' not supported between 'int' and 'NoneType'``
   escaped the handler, so the connection dropped with zero bytes
   (live: Arsenal hub). A result now requires BOTH scores; a
   one-sided record is listed with the fixtures and contributes no
   W/D/L or goals.
"""
import os, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('DATABASE_PATH', str(Path('/tmp') / 'kooora-hubregr-shared.db'))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(Path('/tmp') / 'kooora-hubregr-shared-canonical.db'))
sys.path.insert(0, str(ROOT)); sys.path.append(str(ROOT / 'services' / 'api'))

import server
from services.api.team_hub import build_team_hub


def _match(mid, home, away, hs, as_, kickoff, status='FT'):
    return {'id': mid, 'home': home, 'away': away, 'home_score': hs,
            'away_score': as_, 'status': status, 'minute': 90,
            'kickoff': kickoff, 'league': 'Serie A', 'country': 'Italy',
            'source': 'espn', 'demo': False, 'events': []}


class HubRegressionTests(unittest.TestCase):
    def setUp(self):
        from services.api.db import PrimaryStore
        from services.api.persistence import CanonicalStore
        self.primary_path = Path('/tmp') / 'kooora-hubregr.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubregr-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        self.canonical = CanonicalStore(self.canonical_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())

    def test_squad_found_beyond_search_window(self):
        with self.store.connect() as c:
            server.save_match(c, _match('m-inter-1', 'Inter', 'Torino', 2, 0,
                                        '2026-11-21T19:45:00Z'), 'espn')
        # 150 filler players from another club; their names sort first,
        # so a single 100-row search window contains ONLY fillers.
        for i in range(150):
            self.canonical.ensure_entity(
                'player', f'Aaa Filler {i:03d}',
                {'team': 'Filler FC', 'position': 'Midfielder',
                 'source': 'thesportsdb'},
                entity_id=f'player:filler:{i:03d}')
        # The club's own roster records, sorting past the window.
        for j, name in enumerate(('Lautaro Martinez', 'Marcus Thuram',
                                  'Yann Sommer')):
            self.canonical.ensure_entity(
                'player', name,
                {'team': 'Inter', 'position': 'Forward',
                 'source': 'thesportsdb'},
                entity_id=f'player:thesportsdb:77{j}')
        hub = build_team_hub(self.store.connect, self.canonical_path,
                             'team:inter')
        self.assertIsNotNone(hub)
        names = [p['name'] for p in hub['squad']]
        self.assertEqual(sorted(names), ['Lautaro Martinez', 'Marcus Thuram',
                                         'Yann Sommer'])
        self.assertIsNone(hub['squad_note'])

    def test_one_sided_finished_score_does_not_crash(self):
        with self.store.connect() as c:
            # Finished, but the away score was never stored.
            server.save_match(c, _match('m-ars-1', 'Arsenal', 'Chelsea', 2,
                                        None, '2026-11-01T15:00:00Z',
                                        ), 'espn')
            # A complete finished match as the control.
            server.save_match(c, _match('m-ars-2', 'Arsenal', 'Chelsea', 3,
                                        1, '2026-11-08T15:00:00Z'), 'espn')
        hub = build_team_hub(self.store.connect, self.canonical_path,
                             'team:arsenal')
        self.assertIsNotNone(hub)
        # Only the complete match counts; the one-sided record is
        # listed (with the fixtures) but contributes nothing.
        self.assertEqual(hub['stats']['played'], 1)
        self.assertEqual(hub['stats']['won'], 1)
        self.assertEqual(hub['stats']['goals_for'], 3)
        listed = [r['id'] for r in hub['results']] + \
                 [r['id'] for r in hub['fixtures']]
        self.assertIn('m-ars-1', listed)
        self.assertIn('m-ars-2', [r['id'] for r in hub['results']])


if __name__ == '__main__':
    unittest.main()
