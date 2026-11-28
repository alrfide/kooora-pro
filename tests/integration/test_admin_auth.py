"""Negative auth tests for every admin API route (Phase 2 requirement).

No request here carries a token. Every /api/admin/* endpoint except login must
be rejected by the central server-side gate before its handler runs.
"""
import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('DATABASE_PATH', str(Path(tempfile.gettempdir()) / 'kooora-admin-auth-test.db'))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(Path(tempfile.gettempdir()) / 'kooora-admin-auth-test-canonical.db'))
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))

import server

GET_ROUTES = [
    '/api/admin/monitoring', '/api/admin/me', '/api/admin/summary',
    '/api/admin/reports', '/api/admin/reports/some-id',
    '/api/admin/integration/summary', '/api/admin/integration/sync-runs',
    '/api/admin/integration/match-details?fixture_id=x',
    '/api/admin/integration/identity-review?source=espn&entity_type=team',
    '/api/admin/integration/entities?entity_type=team',
    '/api/admin/integration/identity-suggestions?source=espn&entity_type=team&external_id=x',
    '/api/admin/community/reports', '/api/admin/audit',
    '/api/admin/monetization/subscriptions',
]

POST_ROUTES = [
    '/api/admin/community/moderate', '/api/admin/hub/transfers',
    '/api/admin/reports/generate', '/api/admin/matches',
    '/api/admin/integration/identity-review/link', '/api/admin/events',
    '/api/admin/events/delete', '/api/admin/broadcast/entry',
    '/api/admin/broadcast/override', '/api/admin/push/test',
    '/api/admin/matches/delete', '/api/admin/logout',
]


class AdminAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _request(self, path, method='GET', body=None):
        url = f'http://127.0.0.1:{self.port}{path}'
        data = json.dumps(body or {}).encode('utf-8') if method == 'POST' else None
        # Windows can abort a keep-alive socket between rapid requests; retry
        # transient connection resets so the assertion is about auth, not TCP.
        for attempt in range(3):
            req = urllib.request.Request(url, data=data, method=method,
                                         headers={'Content-Type': 'application/json'})
            try:
                with urllib.request.urlopen(req, timeout=10) as response:
                    return response.status, response.read()
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read()
            except (ConnectionError, TimeoutError):
                if attempt == 2:
                    raise

    def test_every_admin_get_requires_authentication(self):
        for path in GET_ROUTES:
            with self.subTest(path=path):
                status, body = self._request(path)
                self.assertEqual(status, 401, f'{path}: {body[:200]!r}')
                self.assertIn('authentication required', json.loads(body)['error'])

    def test_every_admin_post_requires_authentication(self):
        for path in POST_ROUTES:
            with self.subTest(path=path):
                status, body = self._request(path, method='POST')
                self.assertEqual(status, 401, f'{path}: {body[:200]!r}')
                self.assertIn('authentication required', json.loads(body)['error'])

    def test_login_route_is_public_but_validates_credentials(self):
        status, body = self._request('/api/admin/login', method='POST',
                                     body={'username': 'nobody', 'password': 'wrong'})
        self.assertEqual(status, 401)
        self.assertIn('invalid credentials', json.loads(body)['error'])

    def test_forged_client_role_header_is_ignored(self):
        req = urllib.request.Request(
            f'http://127.0.0.1:{self.port}/api/admin/summary',
            headers={'X-Role': 'admin', 'Authorization': 'Bearer not-a-real-token'})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(ctx.exception.code, 401)


if __name__ == '__main__':
    unittest.main()
