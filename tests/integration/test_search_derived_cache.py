"""Integration: /api/search caches the derived-player derivation (daily audit cycle 130).

Live check 2026-12-03: a cold player search took ~5 s while team/league/
match searches took ~1 s, and a cold Arabic search took ~10 s -- every
``_search_collect`` call re-derived ALL player profiles from the stored
lineups (a full Python scan of every persisted summary), once per Latin
expansion of an Arabic query. The derivation is now cached in APP_CACHE
for INTELLIGENCE_TTL (300 s, the established TTL for derived
intelligence data); search results are not a live-scores surface, so a
few minutes of staleness is acceptable and the 30 s response cache
already permits it.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-search-derived-cache.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-search-derived-cache-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402
from services.api import derived_players as derived_mod  # noqa: E402

FIXTURES = [
    {"id": "espn-dc-1", "league": "Premier League", "country": "England",
     "home": "Arsenal", "away": "Chelsea", "home_score": 2, "away_score": 0,
     "status": "FT", "minute": 90, "kickoff": "2026-11-29T17:30:00Z",
     "source": "espn", "demo": False, "events": []},
]


def _get(path):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (SearchDerivedCacheIntegrationTests.port, path), timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


class SearchDerivedCacheIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "search.db")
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
        # One stored lineup, so the derivation is non-empty: two players
        # only findable through the derived-player fallback (no canonical
        # player entities exist, which is exactly the degraded-store case
        # the fallback serves).
        _canon.record_source("espn", "lineup", "espn-dc-1:arsenal", {
            "team": "Arsenal", "fixture_id": "espn-dc-1",
            "players": [
                {"name": "Bukayo Saka", "position": "MID", "starter": True},
                {"name": "Martin Odegaard", "position": "MID", "starter": True},
            ]})
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls._original = derived_mod.derived_player_profiles
        cls.calls = []
        def counting(*args, **kwargs):
            cls.calls.append(1)
            return cls._original(*args, **kwargs)
        derived_mod.derived_player_profiles = counting

    @classmethod
    def tearDownClass(cls):
        derived_mod.derived_player_profiles = cls._original
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls._folder.cleanup()
        server.PRIMARY_STORE = cls._store
        server.CANONICAL_DB = cls._canonical
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()

    def setUp(self):
        # Each test starts from a cold derivation cache but keeps the
        # counting wrapper; the response cache is cleared so every HTTP
        # search reaches _search_collect.
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        type(self).calls.clear()

    def test_second_player_search_reuses_derivation(self):
        first = _get("/api/search?q=saka&type=player")
        self.assertEqual([p["name"] for p in first["items"]], ["Bukayo Saka"])
        second = _get("/api/search?q=odegaard&type=player")
        self.assertEqual([p["name"] for p in second["items"]], ["Martin Odegaard"])
        # Two different player terms, one derivation: the second search
        # reused the cached derived-player list.
        self.assertEqual(len(type(self).calls), 1)

    def test_cache_clear_forces_rederivation(self):
        _get("/api/search?q=saka&type=player")
        self.assertEqual(len(type(self).calls), 1)
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        _get("/api/search?q=odegaard&type=player")
        self.assertEqual(len(type(self).calls), 2)

    def test_new_lineup_invalidates_derivation_cache(self):
        # The fingerprint keys the cache: a lineup recorded after the
        # first search must be visible to the next one, not hidden
        # behind the cached derivation (the overlay suite records a
        # lineup mid-class and searches for it right after).
        first = _get("/api/search?q=saka&type=player")
        self.assertEqual([p["name"] for p in first["items"]], ["Bukayo Saka"])
        from services.api.persistence import CanonicalStore
        CanonicalStore(server.CANONICAL_DB).record_source("espn", "lineup", "espn-dc-1:chelsea", {
            "team": "Chelsea", "fixture_id": "espn-dc-1",
            "players": [{"name": "Test Striker", "position": "ST", "starter": True}]})
        second = _get("/api/search?q=striker&type=player")
        self.assertEqual([p["name"] for p in second["items"]], ["Test Striker"])
        self.assertEqual(len(type(self).calls), 2)

    def test_cached_results_match_uncached(self):
        cold = _get("/api/search?q=saka&type=player")
        warm = _get("/api/search?q=saka&type=player")
        # Second call is served from the 30 s response cache; clear it so
        # the third call exercises the derivation cache instead.
        server.RESPONSE_CACHE.invalidate_all()
        cached = _get("/api/search?q=saka&type=player")
        self.assertEqual(cold["items"], warm["items"])
        self.assertEqual(cold["items"], cached["items"])
        self.assertEqual(len(type(self).calls), 1)


if __name__ == "__main__":
    unittest.main()
