"""Neon transfer guards (audit cycle 17, 2026-11-30).

Regression tests for the 6.4 GB data-transfer overrun (Neon free plan,
5 GB/period): the SEO context was rebuilt from the stores on every
deep-link render (save_match cleared it on every write; the ESPN
refresh writes ~350 matches every 30 s), and the intelligence boards
re-derived from full scans on every request with no cache.
"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
import server  # noqa: E402

FIXTURES = [
    {"id": "espn-guard-1", "league": "Premier League", "country": "England",
     "home": "Arsenal", "away": "Chelsea", "home_score": 2, "away_score": 1,
     "status": "FT", "minute": 90, "kickoff": "2026-11-27T20:00:00Z",
     "source": "espn", "demo": False, "events": []},
    {"id": "espn-guard-2", "league": "Premier League", "country": "England",
     "home": "Liverpool", "away": "Arsenal", "home_score": 1, "away_score": 1,
     "status": "FT", "minute": 90, "kickoff": "2026-11-28T17:30:00Z",
     "source": "espn", "demo": False, "events": []},
]


class NeonTransferGuardTests(unittest.TestCase):
    """Drive the real handler with a deterministic, isolated store."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "guard.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in FIXTURES:
                server.save_match(connection, fixture, "espn")
            connection.execute(
                "INSERT INTO events(id,match_id,minute,type,detail,team,player,source)"
                " VALUES(?,?,?,?,?,?,?,?)",
                ("ev-guard-1", "espn-guard-1", 10, "goal", "", "Arsenal",
                 "Guard Striker", "espn"))
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        CanonicalStore(canonical)
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.SEO_CONTEXT_CACHE.update(at=0, data=None, invalidated_at=0.0)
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
        server.SEO_CONTEXT_CACHE.update(at=0, data=None, invalidated_at=0.0)
        cls._folder.cleanup()

    def setUp(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()

    def clear_caches(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()

    def get(self, path):
        # Cache-Control: no-cache bypasses the 20 s HTTP RESPONSE_CACHE
        # so these requests exercise the APP_CACHE layer under test
        # directly (on unpatched code the second GET would recompute and
        # see the new data, failing the test).
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            headers={"Cache-Control": "no-cache"})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    @staticmethod
    def _wait_for_seo_rebuild(old_matches, timeout=10.0):
        """Poll until the background SEO refresh replaces the context."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            data = server.SEO_CONTEXT_CACHE.get("data")
            if data is not None and data[0] is not old_matches:
                return True
            time.sleep(0.05)
        return False

    def test_seo_context_survives_repeated_save_match(self):
        """save_match invalidates the SEO context at most once per TTL
        window — it must not clear it on every write.

        Audit cycle 123: invalidation no longer clears the context to
        None (that forced the next deep-link request to pay a ~13 s
        synchronous full-scan rebuild); the stale context is served
        and rebuilt once in the background. The throttle — at most one
        rebuild per TTL window — is unchanged."""
        server.SEO_CONTEXT_CACHE.update(at=0, data=None, invalidated_at=0.0)
        handler = object.__new__(server.Handler)
        matches1, _by_id, _teams, _leagues, _players, _store = handler._seo_context()
        self.assertGreaterEqual(len(matches1), 2)
        self.assertIsNotNone(server.SEO_CONTEXT_CACHE["data"])
        # First write after the build opens the throttle window: the
        # context is marked stale but kept, so it is still served.
        with self.store.connect() as connection:
            server.save_match(connection, dict(
                FIXTURES[0], id="espn-guard-w0",
                kickoff="2026-11-29T19:00:00Z"), "espn")
        self.assertIsNotNone(server.SEO_CONTEXT_CACHE["data"])
        self.assertIs(server.SEO_CONTEXT_CACHE["data"][0], matches1)
        # The next read serves the stale context at once and rebuilds
        # it once in the background.
        served, _a, _b, _c, _d, _e = handler._seo_context()
        self.assertIs(served, matches1)
        self.assertTrue(self._wait_for_seo_rebuild(matches1),
                        "background SEO refresh did not replace the stale context")
        matches2 = server.SEO_CONTEXT_CACHE["data"][0]
        # Further writes inside the window must NOT re-invalidate.
        for i in range(3):
            with self.store.connect() as connection:
                server.save_match(connection, dict(
                    FIXTURES[0], id=f"espn-guard-x{i}",
                    kickoff="2026-11-29T20:00:00Z"), "espn")
        self.assertIsNotNone(server.SEO_CONTEXT_CACHE["data"])
        self.assertIs(server.SEO_CONTEXT_CACHE["data"][0], matches2)
        # Once the throttle window has passed, the next write marks it
        # stale again (data kept, not cleared).
        server.SEO_CONTEXT_CACHE["invalidated_at"] = time.time() - 1000
        with self.store.connect() as connection:
            server.save_match(connection, dict(
                FIXTURES[0], id="espn-guard-x9",
                kickoff="2026-11-29T21:00:00Z"), "espn")
        self.assertIsNotNone(server.SEO_CONTEXT_CACHE["data"])
        self.assertIs(server.SEO_CONTEXT_CACHE["data"][0], matches2)
        server.SEO_CONTEXT_CACHE.update(at=0, data=None, invalidated_at=0.0)

    def test_seo_context_ttl_is_five_minutes(self):
        """A 60 s-old context is reused (old TTL was 30 s); a 301 s-old
        one is served stale at once and rebuilt once in the background
        (audit cycle 123: no synchronous full-scan rebuild on the
        request path). This is the bound that stops a rebuild per
        deep-link render under crawler traffic."""
        self.assertEqual(server.SEO_CONTEXT_TTL, 300)
        server.SEO_CONTEXT_CACHE.update(at=0, data=None, invalidated_at=0.0)
        handler = object.__new__(server.Handler)
        matches1, _a, _b, _c, _d, _e = handler._seo_context()
        server.SEO_CONTEXT_CACHE["at"] = time.time() - 60
        matches2, _a, _b, _c, _d, _e = handler._seo_context()
        self.assertIs(matches2, matches1)
        server.SEO_CONTEXT_CACHE["at"] = time.time() - 301
        matches3, _a, _b, _c, _d, _e = handler._seo_context()
        self.assertIs(matches3, matches1)
        self.assertTrue(self._wait_for_seo_rebuild(matches1),
                        "background SEO refresh did not replace the stale context")
        server.SEO_CONTEXT_CACHE.update(at=0, data=None, invalidated_at=0.0)

    def test_top_scorers_cached_across_data_change(self):
        status, first = self.get("/api/stats/top-scorers")
        self.assertEqual(status, 200)
        self.assertEqual(first["items"][0]["player"], "Guard Striker")
        with self.store.connect() as connection:
            connection.execute(
                "INSERT INTO events(id,match_id,minute,type,detail,team,player,source)"
                " VALUES(?,?,?,?,?,?,?,?)",
                ("ev-guard-2", "espn-guard-1", 55, "goal", "", "Arsenal",
                 "Second Striker", "espn"))
        _status, second = self.get("/api/stats/top-scorers")
        self.assertEqual(second, first)  # cached: no re-scan, no new name
        self.clear_caches()
        _status, third = self.get("/api/stats/top-scorers")
        players = {item["player"] for item in third["items"]}
        self.assertIn("Second Striker", players)

    def test_elo_cached_across_data_change(self):
        status, first = self.get("/api/ratings/elo")
        self.assertEqual(status, 200)
        counted_first = first["matches_counted"]
        with self.store.connect() as connection:
            server.save_match(connection, dict(
                FIXTURES[0], id="espn-guard-3", home="Arsenal",
                away="Liverpool", home_score=3, away_score=0,
                kickoff="2026-11-29T20:00:00Z"), "espn")
        _status, second = self.get("/api/ratings/elo")
        self.assertEqual(second["matches_counted"], counted_first)
        self.clear_caches()
        _status, third = self.get("/api/ratings/elo")
        self.assertEqual(third["matches_counted"], counted_first + 1)

    def test_scouting_players_cached_across_data_change(self):
        """Audit cycle 30: /api/scouting/players scans the whole store
        per call (canonical catalogue + derived lineups/events), so it
        gets the same 300 s APP_CACHE as the other intelligence boards.
        The canonical store starts empty here, so the first response is
        an empty derived list; a lineup added afterwards must stay
        invisible until the cache is cleared."""
        status, first = self.get("/api/scouting/players")
        self.assertEqual(status, 200)
        self.assertEqual(first["items"], [])
        from services.api.persistence import CanonicalStore
        store = CanonicalStore(server.CANONICAL_DB)
        store.record_source("espn", "lineup", "espn-guard-1:arsenal", {
            "fixture_id": "espn-guard-1", "team": "Arsenal",
            "players": [{"name": "Guard Striker", "position": "ST",
                         "starter": True}]})
        _status, second = self.get("/api/scouting/players")
        self.assertEqual(second, first)  # cached: no re-scan
        self.clear_caches()
        _status, third = self.get("/api/scouting/players")
        players = {item["player"] for item in third["items"]}
        self.assertIn("Guard Striker", players)
        self.assertEqual(
            third["source"], "derived-from-stored-lineups-and-events")
