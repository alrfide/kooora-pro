"""HTTP-level browser/CDN cache and conditional-GET tests."""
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
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-phase4-cache.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-phase4-cache-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402


class HttpCacheTests(unittest.TestCase):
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

    def _request(self, path, headers=None):
        for attempt in range(3):
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=headers or {})
            try:
                with urllib.request.urlopen(req, timeout=10) as response:
                    return response.status, response.read(), dict(response.headers)
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read(), dict(exc.headers)
            except (ConnectionError, TimeoutError, http.client.RemoteDisconnected):
                if attempt == 2:
                    raise

    def test_anonymous_public_get_is_cached_and_invalidated_on_write(self):
        server.RESPONSE_CACHE.invalidate_all()
        status, first, headers = self._request("/api/matches?limit=2")
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Cache"], "MISS")
        self.assertIn("public", headers["Cache-Control"])
        self.assertIn("s-maxage", headers["CDN-Cache-Control"])
        self.assertIn("Authorization", headers["Vary"])

        status, second, headers = self._request("/api/matches?limit=2")
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Cache"], "HIT")
        self.assertEqual(first, second, "cached response must be byte-identical")

        server.publish_stream_change("cache-test")
        status, _, headers = self._request("/api/matches?limit=2")
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Cache"], "MISS")

    def test_no_cache_request_header_bypasses_the_cache(self):
        server.RESPONSE_CACHE.invalidate_all()
        self._request("/api/leagues")
        status, _, headers = self._request("/api/leagues", headers={"Cache-Control": "no-cache"})
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn("X-Cache", headers)

    def test_private_endpoint_is_never_cached(self):
        status, _, headers = self._request("/api/v1/admin/summary")
        self.assertEqual(status, 401)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn("CDN-Cache-Control", headers)

    def test_static_asset_supports_etag_and_304(self):
        status, body, headers = self._request("/app.js")
        self.assertEqual(status, 200)
        self.assertTrue(body)
        self.assertIn("ETag", headers)
        self.assertIn("max-age=3600", headers["Cache-Control"])
        self.assertIn("max-age=3600", headers["CDN-Cache-Control"])

        status, body, _ = self._request("/app.js", headers={"If-None-Match": headers["ETag"]})
        self.assertEqual(status, 304)
        self.assertEqual(body, b"")

    def test_swagger_document_can_be_cdn_cached(self):
        status, payload, headers = self._request("/api/v1/openapi.json")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload)["openapi"], "3.1.0")
        self.assertIn("s-maxage", headers["CDN-Cache-Control"])


if __name__ == "__main__":
    unittest.main()
