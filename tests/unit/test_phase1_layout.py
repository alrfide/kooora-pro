"""Phase 1 guardrails: monorepo layout and static bundle location."""
import os, sys, tempfile, threading, unittest, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('DATABASE_PATH', str(Path(tempfile.gettempdir()) / 'kooora-phase1-test.db'))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(Path(tempfile.gettempdir()) / 'kooora-phase1-test-canonical.db'))
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))


class LayoutTests(unittest.TestCase):
    REQUIRED = [
        'apps/web', 'apps/admin',
        'services/api/matches', 'services/api/leagues', 'services/api/players',
        'services/api/teams', 'services/api/news', 'services/api/community',
        'services/api/ratings', 'services/api/admin', 'services/workers',
        'packages/shared-types', 'packages/ui-kit', 'packages/config',
        'database/migrations', 'database/seeds',
        'infra/docker', 'infra/ci', 'docs',
        'tests/unit', 'tests/integration', 'tests/e2e',
    ]

    def test_monorepo_directories_exist(self):
        for rel in self.REQUIRED:
            self.assertTrue((ROOT / rel).is_dir(), f'missing directory: {rel}')

    def test_legacy_top_level_directories_are_gone(self):
        for rel in ('frontend', 'integration', 'scripts', 'free'):
            self.assertFalse((ROOT / rel).exists(), f'legacy directory remains: {rel}')

    def test_gateway_and_workers_are_at_their_new_paths(self):
        for rel in ('services/api/server.py', 'services/api/db.py',
                    'services/workers/sync_espn.py',
                    'infra/docker/Dockerfile.free', 'infra/docker/start-free.sh',
                    'infra/deploy/render.yaml'):
            self.assertTrue((ROOT / rel).is_file(), f'missing file: {rel}')


class StaticBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        from http.server import ThreadingHTTPServer
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path):
        with urllib.request.urlopen(f'http://127.0.0.1:{self.port}{path}', timeout=10) as resp:
            return resp.status, resp.read()

    def test_home_page_is_served_from_apps_web(self):
        status, body = self._get('/')
        self.assertEqual(status, 200)
        self.assertIn(b'KOOORA PRO', body)

    def test_app_js_is_served_from_apps_web(self):
        status, body = self._get('/app.js')
        self.assertEqual(status, 200)
        self.assertIn(b'fetch', body)


if __name__ == '__main__':
    unittest.main()
