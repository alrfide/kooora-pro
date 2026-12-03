"""Integration: /sitemap.xml caches its groups + rendered XML beyond the
20 s API default (daily audit cycle 131).

Live check 2026-12-03: /sitemap.xml took ~5.0 s on every hit more than
20 s after the previous one (4.74 s cold, 0.51 s immediate retry, 5.49 s
after 25 s, 0.77 s immediate retry) -- ``_seo_groups`` /
``sitemap_xml`` / ``sitemap_child_xml`` stored their results in
APP_CACHE with no explicit TTL, so they inherited the 20 s API_CACHE_TTL
default and ``collect_sitemap_groups`` (full stored-data scan) ran on
nearly every crawler hit. The sitemap is a discovery hint, not a live
surface, so groups + rendered XML now live for SEO_SITEMAP_TTL (30 min,
one maintenance-tick cadence); newsroom publish/archive still invalidates
``seo:groups`` immediately.
"""
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-sitemap-cache.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-sitemap-cache-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402
from services.api import seo_pages as seo_mod  # noqa: E402

FIXTURES = [
    {"id": "espn-sc-1", "league": "Premier League", "country": "England",
     "home": "Arsenal", "away": "Chelsea", "home_score": 2, "away_score": 0,
     "status": "FT", "minute": 90, "kickoff": "2026-11-29T17:30:00Z",
     "source": "espn", "demo": False, "events": []},
]


def _get(path):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (SitemapCacheIntegrationTests.port, path), timeout=30) as resp:
        return resp.read().decode("utf-8")


def _remaining_lifetime(prefix):
    """Remaining seconds on the APP_CACHE local entry whose key starts
    with prefix (memory backend in tests), or None if absent."""
    now = time.time()
    for name, (expires, _value) in server.APP_CACHE._local.items():
        if name.startswith("kooora:api:" + prefix):
            return expires - now
    return None


class SitemapCacheIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "sitemap.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in FIXTURES:
                server.save_match(connection, fixture, "espn")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        _canon = CanonicalStore(canonical)
        _canon.ensure_entity("team", "Arsenal", {"country": "England"},
                             entity_id="team:arsenal")
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls._original = seo_mod.collect_sitemap_groups
        cls.calls = []
        def counting(*args, **kwargs):
            cls.calls.append(1)
            return cls._original(*args, **kwargs)
        seo_mod.collect_sitemap_groups = counting

    @classmethod
    def tearDownClass(cls):
        seo_mod.collect_sitemap_groups = cls._original
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls._folder.cleanup()
        server.PRIMARY_STORE = cls._store
        server.CANONICAL_DB = cls._canonical
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()

    def setUp(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        type(self).calls.clear()

    def test_sitemap_index_reuses_groups(self):
        first = _get("/sitemap.xml")
        self.assertIn("<sitemapindex", first)
        second = _get("/sitemap.xml")
        self.assertEqual(first, second)
        # Two index hits, one group build.
        self.assertEqual(len(type(self).calls), 1)

    def test_sitemap_groups_live_beyond_api_default_ttl(self):
        _get("/sitemap.xml")
        remaining = _remaining_lifetime("seo:groups")
        self.assertIsNotNone(remaining, "seo:groups was not cached")
        # The old code inherited the 20 s API default; the fix keeps the
        # groups for SEO_SITEMAP_TTL (30 min). Assert well above 20 s so
        # a relapse to the default fails loudly.
        self.assertGreater(remaining, 600)

    def test_sitemap_child_reuses_groups_and_caches_xml(self):
        _get("/sitemap.xml")
        self.assertEqual(len(type(self).calls), 1)
        child = _get("/sitemap-matches.xml")
        self.assertIn("<urlset", child)
        self.assertIn("/match/espn-sc-1", child)
        # The child render reused the cached groups -- no second build.
        self.assertEqual(len(type(self).calls), 1)
        remaining = _remaining_lifetime("seo:sitemap:matches:")
        self.assertIsNotNone(remaining, "rendered matches sitemap was not cached")
        self.assertGreater(remaining, 600)


if __name__ == "__main__":
    unittest.main()
