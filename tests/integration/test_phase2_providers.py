"""Phase 2 (integration): football.json backbone, dedup and provider worker scripts.

Parsing tests run against REAL payloads recorded live on 2026-11-28
(tests/fixtures/football_json_*.json are excerpts of the actual CC0 season
files, including the Serie A bare-list score variant and an unplayed Ligue 1
match). Dedup tests use unique throwaway stores in the OS temp dir — they never
touch the shared suite databases. Engine/cache/retry tests live in
tests/unit/test_phase2_engine.py.
"""
import json, os, subprocess, sys, tempfile, unittest, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def tmp_db(name):
    """Unique, cross-platform throwaway DB path (no /tmp assumptions, no file locks)."""
    return Path(tempfile.gettempdir()) / f'kooora-phase2-{name}-{uuid.uuid4().hex}.db'

os.environ.setdefault('DATABASE_PATH', str(tmp_db('shared')))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(tmp_db('shared-canonical')))
sys.path.insert(0, str(ROOT)); sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.providers import football_json
import server

FIXTURES = ROOT / 'tests' / 'fixtures'
def fixture(name): return json.loads((FIXTURES / name).read_text(encoding='utf-8'))


class FootballJsonParsingTests(unittest.TestCase):
    def test_en1_real_payload(self):
        records = football_json.parse_matches(fixture('football_json_en1_2024-25.json'), '2024-25', 'en.1')
        self.assertEqual(len(records), 4)
        first = records[0]
        self.assertEqual((first['home'], first['away']), ('Manchester United', 'Fulham'))
        self.assertEqual((first['home_score'], first['away_score']), (1, 0))
        self.assertEqual(first['status'], 'FT')
        self.assertEqual(first['kickoff'], '2024-08-16T20:00:00Z')
        self.assertEqual(first['league'], 'Premier League')
        self.assertEqual(first['source'], 'football-json')
        self.assertFalse(first['demo'])

    def test_serie_a_bare_list_score_variant(self):
        records = football_json.parse_matches(fixture('football_json_it1_2025-26.json'), '2025-26', 'it.1')
        self.assertEqual(len(records), 3)
        self.assertTrue(all(r['status'] == 'FT' for r in records))
        self.assertEqual((records[0]['home_score'], records[0]['away_score']), (0, 0))
        self.assertEqual(records[0]['home'], 'Genoa')  # alias map: Genoa CFC -> Genoa

    def test_unplayed_match_has_no_fabricated_score(self):
        records = football_json.parse_matches(fixture('football_json_fr1_2025-26.json'), '2025-26', 'fr.1')
        unplayed = next(r for r in records if r['status'] == 'NS')
        self.assertIsNone(unplayed['home_score']); self.assertIsNone(unplayed['away_score'])

    def test_bayern_alias_and_stable_id(self):
        records = football_json.parse_matches(fixture('football_json_de1_2025-26.json'), '2025-26', 'de.1')
        bayern = next(r for r in records if 'Bayern' in r['home'])
        self.assertEqual(bayern['home'], 'Bayern Munich')  # FC Bayern München -> platform name
        self.assertEqual((bayern['home_score'], bayern['away_score']), (6, 0))
        again = football_json.parse_matches(fixture('football_json_de1_2025-26.json'), '2025-26', 'de.1')
        self.assertEqual([r['id'] for r in records], [r['id'] for r in again])


class FootballJsonDedupTests(unittest.TestCase):
    def setUp(self):
        from services.api.db import PrimaryStore
        from services.api.sync.multi_provider import upsert_records
        self.upsert_records = upsert_records
        self.path = tmp_db('fj')
        self.path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())

    def _count(self):
        with self.store.connect() as c:
            return c.execute('SELECT COUNT(*) FROM matches').fetchone()[0]

    def test_import_is_fully_idempotent(self):
        records = football_json.parse_matches(fixture('football_json_en1_2024-25.json'), '2024-25', 'en.1')
        first = self.upsert_records(self.store.connect, server.save_match, records, 'football-json')
        self.assertEqual(first['inserted'], 4)
        second = self.upsert_records(self.store.connect, server.save_match, records, 'football-json')
        self.assertEqual(second['inserted'], 0)
        self.assertEqual(second['merged'], 0)
        self.assertEqual(second['unchanged'], 4)
        self.assertEqual(self._count(), 4)

    def test_merges_into_existing_espn_record(self):
        espn_bayern = {'id': 'espn-401888888', 'home': 'Bayern Munich', 'away': 'RB Leipzig',
                       'home_score': 6, 'away_score': 0, 'status': 'FT', 'minute': 90,
                       'kickoff': '2025-08-22T18:30:00Z', 'league': 'Bundesliga',
                       'country': 'Germany', 'source': 'espn', 'demo': False, 'events': []}
        with self.store.connect() as c:
            server.save_match(c, espn_bayern, 'espn')
        records = football_json.parse_matches(fixture('football_json_de1_2025-26.json'), '2025-26', 'de.1')
        report = self.upsert_records(self.store.connect, server.save_match, records, 'football-json')
        self.assertEqual(report['merged'], 1)     # Bayern/Leipzig merges, no duplicate
        self.assertEqual(report['inserted'], 1)   # the other Bundesliga match is new
        self.assertEqual(self._count(), 2)
        with self.store.connect() as c:
            payload = json.loads(c.execute("SELECT payload FROM matches WHERE id='espn-401888888'").fetchone()['payload'])
        self.assertIn('football-json', payload['sources'])

    def test_validate_script_reports_zero_duplicates(self):
        records = football_json.parse_matches(fixture('football_json_en1_2024-25.json'), '2024-25', 'en.1')
        self.upsert_records(self.store.connect, server.save_match, records, 'football-json')
        proc = subprocess.run([sys.executable, str(ROOT / 'services' / 'workers' / 'validate_data.py'),
                               '--database', str(self.path)],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report['duplicate_keys'], 0)
        self.assertEqual(report['matches_missing_provenance'], 0)


class FootballDataSkeletonTests(unittest.TestCase):
    def test_sync_script_is_a_disabled_noop_without_token(self):
        env = {k: v for k, v in os.environ.items() if k != 'FOOTBALL_DATA_TOKEN'}
        proc = subprocess.run([sys.executable, str(ROOT / 'services' / 'workers' / 'sync_football_data.py')],
                              capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('"status": "disabled"', proc.stdout)


if __name__ == '__main__':
    unittest.main()
