"""HTTP smoke tests for the versioned Phase 3 API contract."""
import http.client
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-phase3-v1.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-phase3-v1-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402


class VersionedApiHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for env_name in ("DATABASE_PATH", "CANONICAL_DATABASE_PATH"):
            with sqlite3.connect(os.environ[env_name]) as connection:
                connection.executescript(primary_db.SQLITE_SCHEMA_SQL)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _request(self, path, method="GET", body=None, headers=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        all_headers = {"Content-Type": "application/json"}
        all_headers.update(headers or {})
        for attempt in range(3):
            req = urllib.request.Request(url, data=data, method=method, headers=all_headers)
            try:
                with urllib.request.urlopen(req, timeout=10) as response:
                    return response.status, response.read(), dict(response.headers)
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read(), dict(exc.headers)
            except (ConnectionError, TimeoutError, http.client.RemoteDisconnected):
                if attempt == 2:
                    raise

    def _get_json(self, path):
        status, payload, _ = self._request(path)
        self.assertEqual(status, 200, f"{path}: {payload[:200]!r}")
        return json.loads(payload)

    def test_liveness_and_openapi_are_served_under_v1(self):
        self.assertTrue(self._get_json("/api/v1/health/ping")["ok"])
        document = self._get_json("/api/v1/openapi.json")
        self.assertEqual(document["openapi"], "3.1.0")
        self.assertIn("/api/v1/matches", document["paths"])

    def test_swagger_ui_is_served(self):
        status, payload, _ = self._request("/api/v1/docs")
        self.assertEqual(status, 200)
        self.assertIn(b"SwaggerUIBundle", payload)
        self.assertIn(b"/api/v1/openapi.json", payload)

    def test_compat_controller_reuses_legacy_handlers(self):
        payload = self._get_json("/api/v1/matches?limit=2")
        self.assertIsInstance(payload, dict)
        self.assertTrue(self._get_json("/api/v1/health/ping")["ok"])

    def test_query_validation_is_mandatory_and_reports_issues(self):
        status, payload, _ = self._request("/api/v1/calendar?from=not-a-date")
        self.assertEqual(status, 400)
        document = json.loads(payload)
        self.assertEqual(document["error"], "validation_failed")
        self.assertEqual(document["issues"][0]["path"], "from")
        self.assertEqual(document["issues"][0]["code"], "pattern")

    def test_body_validation_is_mandatory_and_reports_issues(self):
        status, payload, _ = self._request(
            "/api/v1/auth/register", method="POST",
            body={"username": "valid_user", "email": "fan@example.com", "password": "short"})
        self.assertEqual(status, 400)
        document = json.loads(payload)
        self.assertEqual(document["error"], "validation_failed")
        self.assertIn("password", {issue["path"] for issue in document["issues"]})

    def test_valid_body_reaches_the_legacy_handler(self):
        status, payload, _ = self._request(
            "/api/v1/community/posts", method="POST", body={})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(payload)["error"], "validation_failed")

    def test_admin_v1_routes_keep_the_server_side_gate(self):
        for path in ("/api/v1/admin/summary", "/api/v1/admin/monitoring"):
            with self.subTest(path=path):
                status, payload, _ = self._request(path)
                self.assertEqual(status, 401, f"{path}: {payload[:200]!r}")
                self.assertIn("authentication required", json.loads(payload)["error"])
        status, payload, _ = self._request(
            "/api/v1/admin/summary", headers={"X-Role": "admin", "Authorization": "Bearer forged"})
        self.assertEqual(status, 401)

    def test_admin_login_is_public_but_still_validates_credentials(self):
        status, payload, _ = self._request(
            "/api/v1/admin/login", method="POST",
            body={"username": "nobody", "password": "wrong-password"})
        self.assertEqual(status, 401)
        self.assertIn("invalid credentials", json.loads(payload)["error"])


if __name__ == "__main__":
    unittest.main()
