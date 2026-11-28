"""Smoke test for the standalone admin console server and its API proxy."""
import importlib, json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('DATABASE_PATH', str(Path(tempfile.gettempdir()) / 'kooora-admin-console-test.db'))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(Path(tempfile.gettempdir()) / 'kooora-admin-console-test-canonical.db'))
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))

import server


class AdminConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gateway = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.gateway_port = cls.gateway.server_address[1]
        cls.gateway_thread = threading.Thread(target=cls.gateway.serve_forever, daemon=True)
        cls.gateway_thread.start()

        os.environ['API_UPSTREAM'] = f'http://127.0.0.1:{cls.gateway_port}'
        admin_app = importlib.import_module('services.api.admin.app')
        cls.console = ThreadingHTTPServer(('127.0.0.1', 0), admin_app.AdminHandler)
        cls.console_port = cls.console.server_address[1]
        cls.console_thread = threading.Thread(target=cls.console.serve_forever, daemon=True)
        cls.console_thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.console.shutdown(); cls.console.server_close()
        cls.gateway.shutdown(); cls.gateway.server_close()

    def _get(self, path):
        with urllib.request.urlopen(f'http://127.0.0.1:{self.console_port}{path}', timeout=10) as response:
            return response.status, response.read(), response.headers

    def test_console_serves_only_admin_assets(self):
        status, body, headers = self._get('/')
        self.assertEqual(status, 200)
        self.assertIn(b'Admin workspace', body)
        self.assertIn(b'noindex', body)
        self.assertEqual(headers.get('X-Frame-Options'), 'DENY')

    def test_console_serves_admin_js(self):
        status, body, _ = self._get('/admin.js')
        self.assertEqual(status, 200)
        self.assertIn(b'/api/admin/login', body)

    def test_console_proxies_public_api(self):
        status, body, _ = self._get('/api/health/ping')
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)['ok'])

    def test_console_refuses_unauthenticated_admin_proxy_call(self):
        request = urllib.request.Request(
            f'http://127.0.0.1:{self.console_port}/api/admin/summary',
            data=b'{}', method='POST', headers={'Content-Type': 'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(request, timeout=10)
        self.assertEqual(ctx.exception.code, 401)


if __name__ == '__main__':
    unittest.main()
