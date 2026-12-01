"""Clean deep links to SPA sections must redirect, not 404 (audit cycle 79).

Live symptom found 2026-12-01 by rotation: GET /transfers (and the
other eleven clean section URLs) returned HTTP 404 with a bare Python
"Error response / File not found" page. The SPA is hash-routed
(app.js PAGE_SECTIONS / pageFromHash), so a shared or typed clean URL
never opened the section it named -- only /#transfers works in-site.

The fix redirects exactly the twelve known section slugs to their
hash route (302, so the mapping stays a routing shim, not a permanent
URL move). Anything else keeps the plain 404: unknown paths must
never return 200, and real static files (e.g. /views/transfers.js)
must still serve 200.
"""
import http.client
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-section-links.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-section-links-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
import server  # noqa: E402

SECTIONS = (
    "home", "matches", "leagues", "news", "transfers", "calendar",
    "directory", "predictions", "scouting", "community", "fan", "about",
)


class SectionLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "sections.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        CanonicalStore(canonical)
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        server.PRIMARY_STORE = cls._store
        server.CANONICAL_DB = cls._canonical
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls._folder.cleanup()

    def _get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read()
        headers = dict(resp.getheaders())
        conn.close()
        return resp.status, headers, body

    def test_every_section_slug_redirects_to_its_hash_route(self):
        for slug in SECTIONS:
            with self.subTest(slug=slug):
                status, headers, _ = self._get("/" + slug)
                self.assertEqual(status, 302)
                self.assertEqual(headers.get("Location"), "/#" + slug)

    def test_trailing_slash_redirects_too(self):
        status, headers, _ = self._get("/transfers/")
        self.assertEqual(status, 302)
        self.assertEqual(headers.get("Location"), "/#transfers")

    def test_query_string_is_dropped(self):
        status, headers, _ = self._get("/transfers?from=home")
        self.assertEqual(status, 302)
        self.assertEqual(headers.get("Location"), "/#transfers")

    def test_unknown_path_still_404s(self):
        # On the pre-fix code /transfers answered this same 404; the
        # fix must not turn unknown paths into 200s or redirects.
        status, _, body = self._get("/not-a-section")
        self.assertEqual(status, 404)
        self.assertIn(b"Error response", body)

    def test_static_view_file_still_serves(self):
        status, _, body = self._get("/views/transfers.js")
        self.assertEqual(status, 200)
        self.assertTrue(body.strip(), "transfers view must not be empty")


if __name__ == "__main__":
    unittest.main()
