"""History import commits per season (2026-12-06 restructure).

Regression: sync_football_json.py used to accumulate every season and
call upsert_records ONCE. upsert_records opens a single transaction
for its whole batch, so the full import (~5,800 matches) sat in one
transaction against the Supabase Nano store: nothing was visible until
the final commit (an hour-plus into run 47595581196), the site deploy's
boot DDL queued behind its locks (dep-dcabvmbrjlhs739f3hr0
update_failed), and any late failure would have rolled the entire
import back. main() now upserts per season and aggregates the totals.
These tests pin the semantics the restructure relies on: each season's
upsert commits independently and is immediately visible, and the
per-season path lands exactly what the single-batch path landed.
"""
import json, os, sys, tempfile, unittest, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def tmp_db(name):
    return Path(tempfile.gettempdir()) / f'kooora-hist-{name}-{uuid.uuid4().hex}.db'


os.environ.setdefault('DATABASE_PATH', str(tmp_db('shared')))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(tmp_db('shared-canonical')))
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.providers import football_json
from services.api.db import PrimaryStore
from services.api.sync.multi_provider import upsert_records
import server

FIXTURES = ROOT / 'tests' / 'fixtures'


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding='utf-8'))


class PerSeasonCommitTests(unittest.TestCase):
    def setUp(self):
        self.path = tmp_db('per-season')
        self.path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())

    def tearDown(self):
        self.path.unlink(missing_ok=True)

    def _count(self):
        with self.store.connect() as c:
            return c.execute('SELECT COUNT(*) FROM matches').fetchone()[0]

    def test_seasons_commit_independently_and_aggregate(self):
        season_a = football_json.parse_matches(
            fixture('football_json_en1_2024-25.json'), '2024-25', 'en.1')
        season_b = football_json.parse_matches(
            fixture('football_json_fr1_2025-26.json'), '2025-26', 'fr.1')

        out_a = upsert_records(self.store.connect, server.save_match,
                               season_a, 'football-json')
        # Season A is committed and visible BEFORE season B is touched —
        # the property the single-batch import did not have.
        self.assertEqual(self._count(), out_a['inserted'])
        self.assertGreater(out_a['inserted'], 0)

        out_b = upsert_records(self.store.connect, server.save_match,
                               season_b, 'football-json')
        self.assertEqual(self._count(),
                         out_a['inserted'] + out_b['inserted'])

        # Re-running both seasons (the weekly schedule) stays idempotent.
        again_a = upsert_records(self.store.connect, server.save_match,
                                 season_a, 'football-json')
        self.assertEqual(again_a['inserted'], 0)
        self.assertEqual(again_a['unchanged'], out_a['inserted'])

    def test_main_upserts_inside_the_season_loop(self):
        src = (ROOT / 'services' / 'workers' / 'sync_football_json.py'
               ).read_text(encoding='utf-8')
        self.assertNotIn('all_records', src,
                         'the single-batch accumulation must not return')
        loop = src.index('for season in seasons:')
        report = src.index("report = {'source': 'football-json'")
        upsert = src.index('upsert_records(server.connect', loop)
        self.assertLess(upsert, report,
                        'upsert_records must run inside the season loop, '
                        'before the report is assembled')
        self.assertIn('totals[key] += outcome[key]', src,
                      'per-season outcomes must be aggregated into totals')


if __name__ == '__main__':
    unittest.main()
