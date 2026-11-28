"""Phase 10 integration: verify the gateway's live SEO/i18n artifacts."""
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
from services.api import seo_verify  # noqa: E402
import server  # noqa: E402

REAL_FIXTURE = {
    "id": "espn-seo-1", "league": "Premier League", "country": "England",
    "home": "Arsenal", "away": "Chelsea", "home_score": 2, "away_score": 1,
    "status": "FT", "minute": 90, "kickoff": "2026-11-27T20:00:00Z",
    "source": "espn", "demo": False, "events": [],
}
DEMO_FIXTURE = dict(REAL_FIXTURE, id="demo-seo-1", demo=True,
                    home="Demo FC", away="Sample United", source="demo")


class LiveSeoContractTests(unittest.TestCase):
    """Drive the real handler with a deterministic, isolated store."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._public_domain = os.environ.get("PUBLIC_DOMAIN")
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "seo.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            server.save_match(connection, REAL_FIXTURE, "espn")
            server.save_match(connection, DEMO_FIXTURE, "demo")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        CanonicalStore(canonical)
        os.environ["PUBLIC_DOMAIN"] = "kooora.test"
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.SEO_CONTEXT_CACHE.update(at=0, data=None)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        server.PRIMARY_STORE = cls._store
        server.CANONICAL_DB = cls._canonical
        if cls._public_domain is None:
            os.environ.pop("PUBLIC_DOMAIN", None)
        else:
            os.environ["PUBLIC_DOMAIN"] = cls._public_domain
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.SEO_CONTEXT_CACHE.update(at=0, data=None)
        cls._folder.cleanup()

    def get(self, path):
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read().decode("utf-8"), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8"), dict(exc.headers)

    def test_served_shell_passes_strict_seo_and_i18n(self):
        status, body, headers = self.get("/")
        self.assertEqual(status, 200)
        self.assertEqual(seo_verify.verify_shell(body, strict=True), [])
        self.assertIn("https://kooora.test/", body)
        self.assertNotIn("kooora.example.com", body)
        self.assertIn("no-cache", headers.get("Cache-Control", ""))

    def test_robots_policy(self):
        status, body, _ = self.get("/robots.txt")
        self.assertEqual(status, 200)
        self.assertEqual(seo_verify.verify_robots(body), [])
        self.assertIn("https://kooora.test/sitemap.xml", body)

    def test_sitemap_index_and_children(self):
        status, body, _ = self.get("/sitemap.xml")
        self.assertEqual(status, 200)
        self.assertEqual(seo_verify.verify_sitemap_index(body, strict=True), [])
        for kind in seo_verify.SITEMAP_KINDS:
            with self.subTest(kind=kind):
                status, child, _ = self.get(f"/sitemap-{kind}.xml")
                self.assertEqual(status, 200)
                self.assertEqual(seo_verify.verify_urlset(child, kind, strict=True), [])
        _status, matches, _headers = self.get("/sitemap-matches.xml")
        self.assertIn("/match/espn-seo-1", matches)
        self.assertNotIn("/match/demo-seo-1", matches)

    def test_deep_pages_carry_canonical_jsonld_and_robots_policy(self):
        status, body, _ = self.get("/match/espn-seo-1")
        self.assertEqual(status, 200)
        self.assertEqual(seo_verify.verify_rendered(
            body, strict=True, expect_noindex=False), [])
        self.assertIn("https://kooora.test/match/espn-seo-1", body)

        status, body, _ = self.get("/match/demo-seo-1")
        self.assertEqual(status, 200)
        self.assertEqual(seo_verify.verify_rendered(
            body, strict=True, expect_noindex=True), [])

    def test_locale_catalogue_matches_shell_hooks(self):
        app_js = (ROOT / "apps" / "web" / "app.js").read_text(encoding="utf-8")
        shell = (ROOT / "apps" / "web" / "index.html").read_text(encoding="utf-8")
        self.assertEqual(seo_verify.verify_i18n(app_js, shell), [])
        self.assertRegex(app_js, r"dir\s*=\s*l\s*===\s*'ar'")


if __name__ == "__main__":
    unittest.main()
