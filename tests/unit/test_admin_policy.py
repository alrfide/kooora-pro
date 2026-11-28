"""Unit tests for the central admin authorization policy and bundle split."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class PolicyTests(unittest.TestCase):
    def setUp(self):
        from services.api.admin import auth
        self.auth = auth
        self.principals = {
            'admin': {'username': 'a', 'role': 'admin'},
            'editor': {'username': 'e', 'role': 'editor'},
            'reviewer': {'username': 'r', 'role': 'reviewer'},
            'analyst': {'username': 'n', 'role': 'analyst'},
        }

    def test_path_detection(self):
        for path in ('/api/admin', '/api/admin/me', '/api/admin/reports/1/edit'):
            self.assertTrue(self.auth.is_admin_path(path))
        for path in ('/api/health', '/api/account/me', '/api/adminish'):
            self.assertFalse(self.auth.is_admin_path(path))
        self.assertTrue(self.auth.is_public_admin_path('/api/admin/login'))
        self.assertFalse(self.auth.is_public_admin_path('/api/admin/logout'))

    def test_admin_may_call_every_route(self):
        for path in ('/api/admin/matches', '/api/admin/hub/transfers',
                     '/api/admin/integration/identity-review/link',
                     '/api/admin/matches/delete', '/api/admin/summary'):
            self.assertTrue(self.auth.authorize(path, self.principals['admin']))

    def test_editor_boundaries(self):
        auth = self.auth
        editor = self.principals['editor']
        self.assertTrue(auth.authorize('/api/admin/matches', editor))
        self.assertTrue(auth.authorize('/api/admin/summary', editor))
        self.assertTrue(auth.authorize('/api/admin/me', editor))
        self.assertFalse(auth.authorize('/api/admin/hub/transfers', editor))
        self.assertFalse(auth.authorize('/api/admin/integration/identity-review/link', editor))
        self.assertFalse(auth.authorize('/api/admin/matches/delete', editor))

    def test_reviewer_and_analyst_boundaries(self):
        auth = self.auth
        reviewer, analyst = self.principals['reviewer'], self.principals['analyst']
        self.assertTrue(auth.authorize('/api/admin/integration/identity-review/link', reviewer))
        self.assertFalse(auth.authorize('/api/admin/matches', reviewer))
        self.assertTrue(auth.authorize('/api/admin/summary', analyst))
        self.assertFalse(auth.authorize('/api/admin/events', analyst))
        self.assertFalse(auth.authorize('/api/admin/events/delete', analyst))

    def test_missing_or_unknown_role_fails_closed(self):
        for principal in (None, {}, {'role': 'superuser'}, {'role': None}, 'admin'):
            self.assertFalse(self.auth.authorize('/api/admin/summary', principal))


class BundleSplitTests(unittest.TestCase):
    def test_public_bundle_has_no_admin_code(self):
        html = (ROOT / 'apps' / 'web' / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'apps' / 'web' / 'app.js').read_text(encoding='utf-8')
        css = (ROOT / 'apps' / 'web' / 'style.css').read_text(encoding='utf-8')
        for needle in ('id="admin"', 'admin-workspace', 'kooora-admin-token',
                       '/api/admin/', 'login-form'):
            self.assertNotIn(needle, html + js, f'public bundle still contains {needle}')
        self.assertNotIn('/* ---------- Admin ---------- */', css)

    def test_admin_bundle_is_self_contained(self):
        html = (ROOT / 'apps' / 'admin' / 'index.html').read_text(encoding='utf-8')
        js = (ROOT / 'apps' / 'admin' / 'admin.js').read_text(encoding='utf-8')
        self.assertIn('id="admin"', html)
        self.assertIn('name="robots" content="noindex', html)
        self.assertIn('/api/admin/login', js)
        self.assertIn('/api/admin/summary', js)
        self.assertNotIn('id="matches"', html)


if __name__ == '__main__':
    unittest.main()
