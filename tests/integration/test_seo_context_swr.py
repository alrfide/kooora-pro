"""SEO context stale-while-revalidate (audit cycle 123).

The deep-link pages (match / team / league / player) share one stored-data
context that is rebuilt by a full scan of matches + lineups + events.
Until cycle 123 that rebuild ran synchronously on the request path every
time the 300 s TTL expired or save_match() invalidated it — live, the
first deep-link hit after expiry paid ~13 s (cycle 121 measurement).

New contract, same bounds:
- a stale context is served at once and rebuilt once in the background;
- save_match() marks the context stale instead of clearing it to None;
- a cold cache (no data at all, e.g. boot) still rebuilds synchronously;
- at most one background rebuild runs at a time, and deep-link pages
  stay at most SEO_CONTEXT_TTL (5 minutes) stale, as before.
"""
import http.client  # noqa: F401  (load stdlib http before services/api/http/ shadows it)
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
import server  # noqa: E402

FIXTURE_A = {
    "id": "espn-swr-a", "league": "Premier League", "country": "England",
    "home": "Arsenal", "away": "Chelsea", "home_score": 2, "away_score": 1,
    "status": "FT", "minute": 90, "kickoff": "2026-11-27T20:00:00Z",
    "source": "espn", "demo": False, "events": [],
}
FIXTURE_B = {
    "id": "espn-swr-b", "league": "La Liga", "country": "Spain",
    "home": "Real Madrid", "away": "Barcelona", "home_score": 1,
    "away_score": 1, "status": "FT", "minute": 90,
    "kickoff": "2026-11-27T20:00:00Z", "source": "espn", "demo": False,
    "events": [],
}
FIXTURE_NEW = {
    "id": "espn-swr-new", "league": "Serie A", "country": "Italy",
    "home": "Inter", "away": "AC Milan", "home_score": 0, "away_score": 0,
    "status": "FT", "minute": 90, "kickoff": "2026-11-28T20:00:00Z",
    "source": "espn", "demo": False, "events": [],
}


def _wait_for_seo_rebuild(old_matches, timeout=10.0):
    """Poll until the background refresh replaces the cached context."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = server.SEO_CONTEXT_CACHE.get("data")
        if data is not None and data[0] is not old_matches:
            return True
        time.sleep(0.05)
    return False


class SeoContextSwrTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "swr.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            server.save_match(connection, FIXTURE_A, "espn")
            server.save_match(connection, FIXTURE_B, "espn")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        CanonicalStore(canonical)
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()

    @classmethod
    def tearDownClass(cls):
        server.PRIMARY_STORE = cls._store
        server.CANONICAL_DB = cls._canonical
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.SEO_CONTEXT_CACHE.update(at=0, data=None, invalidated_at=0.0)
        cls._folder.cleanup()

    def setUp(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.SEO_CONTEXT_CACHE.update(at=0, data=None, invalidated_at=0.0)

    def test_cold_cache_rebuilds_synchronously(self):
        """No data at all (boot): the first read rebuilds on the path."""
        handler = object.__new__(server.Handler)
        matches, _by_id, _teams, _leagues, _players, _store = (
            handler._seo_context())
        self.assertGreaterEqual(len(matches), 2)
        self.assertIsNotNone(server.SEO_CONTEXT_CACHE["data"])
        self.assertIs(server.SEO_CONTEXT_CACHE["data"][0], matches)

    def test_stale_context_served_immediately_and_refreshed_in_background(self):
        """A 301 s-old context is served at once (same object) and a
        background rebuild replaces it — no ~13 s stall on the request."""
        handler = object.__new__(server.Handler)
        matches1, _a, _b, _c, _d, _e = handler._seo_context()
        self.assertGreaterEqual(len(matches1), 2)
        server.SEO_CONTEXT_CACHE["at"] = time.time() - 301
        served, _a, _b, _c, _d, _e = handler._seo_context()
        self.assertIs(served, matches1)
        self.assertTrue(
            _wait_for_seo_rebuild(matches1),
            "background SEO refresh did not replace the stale context")

    def test_save_match_invalidation_serves_stale_then_refreshes(self):
        """save_match() keeps the context (marks it stale) instead of
        clearing it to None; the next read serves it at once and the
        background rebuild picks up the new match."""
        server.SEO_CONTEXT_CACHE["invalidated_at"] = time.time() - 1000
        handler = object.__new__(server.Handler)
        matches1, _a, _b, _c, _d, _e = handler._seo_context()
        self.assertGreaterEqual(len(matches1), 2)
        with self.store.connect() as connection:
            server.save_match(connection, FIXTURE_NEW, "espn")
        self.assertIsNotNone(server.SEO_CONTEXT_CACHE["data"])
        self.assertIs(server.SEO_CONTEXT_CACHE["data"][0], matches1)
        served, _a, _b, _c, _d, _e = handler._seo_context()
        self.assertIs(served, matches1)
        deadline = time.time() + 10.0
        refreshed = False
        while time.time() < deadline:
            data = server.SEO_CONTEXT_CACHE.get("data")
            if data is not None and any(
                    m.get("id") == "espn-swr-new" for m in data[0]):
                refreshed = True
                break
            time.sleep(0.05)
        self.assertTrue(refreshed,
                        "background SEO refresh did not pick up the new match")

    def test_stale_refresh_is_single_flight(self):
        """Two concurrent stale reads spawn exactly one background
        rebuild."""
        handler = object.__new__(server.Handler)
        matches1, _a, _b, _c, _d, _e = handler._seo_context()
        calls = []
        original = server._rebuild_seo_context

        def slow_rebuild():
            calls.append(1)
            time.sleep(0.4)
            return original()

        server._rebuild_seo_context = slow_rebuild
        try:
            server.SEO_CONTEXT_CACHE["at"] = time.time() - 301
            threads = [threading.Thread(target=handler._seo_context)
                       for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            time.sleep(0.8)
            self.assertEqual(len(calls), 1)
        finally:
            server._rebuild_seo_context = original
            self.assertTrue(_wait_for_seo_rebuild(matches1),
                            "background SEO refresh did not finish")


if __name__ == "__main__":
    unittest.main()
