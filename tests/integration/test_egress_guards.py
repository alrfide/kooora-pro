"""Egress guards (2026-12-11, Supabase quota / grace to 2027-01-10).

The consumption pattern that froze Neon (5.805 GB) and exhausted
Supabase: per-request full-table payload transfers. These tests pin
the reductions:
- list_match_details prefilters by fixture in SQL (no 5,000-row
  recency window crossing the wire; old details still found).
- statistics_source_records(mention=...) prefilters by player.
- talent_candidates bulk-reads instead of 500 per-player reports.
- /api/teams/{ref}/hub and /api/hub/talent serve from APP_CACHE
  within INTELLIGENCE_TTL instead of rebuilding per request.
"""
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402
from services.api.player_intelligence import PlayerIntelligence  # noqa: E402


class StorePrefilterTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.db = str(Path(self._folder.name) / "canonical.db")
        self.store = CanonicalStore(self.db)

    def tearDown(self):
        self._folder.cleanup()

    def test_match_details_finds_old_fixture_beyond_recency_window(self):
        # One old detail for the target fixture, then many newer
        # unrelated payloads: the old limit*5 window (limit=2 -> 10
        # rows) would have missed it entirely.
        self.store.record_source("espn", "lineup", "espn-old:arsenal",
                                 {"fixture_id": "espn-old", "team": "Arsenal"})
        for i in range(30):
            self.store.record_source("espn", "lineup", f"espn-new-{i}:chelsea",
                                     {"fixture_id": f"espn-new-{i}", "team": "Chelsea"})
        items = self.store.list_match_details("espn-old", limit=2)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["payload"]["team"], "Arsenal")

    def test_match_details_exact_fixture_only(self):
        self.store.record_source("espn", "event", "ev1",
                                 {"fixture_id": "espn-100", "type": "goal"})
        self.store.record_source("espn", "event", "ev2",
                                 {"fixture_id": "espn-1000", "type": "goal"})
        items = self.store.list_match_details("espn-100", limit=10)
        self.assertEqual([i["external_id"] for i in items], ["ev1"])

    def test_statistics_mention_prefilter(self):
        self.store.record_source("espn", "statistics", "m1:arsenal:stats",
                                 {"fixture_id": "m1", "players": [
                                     {"player_id": "player:one", "goals": 2}]})
        self.store.record_source("espn", "statistics", "m2:chelsea:stats",
                                 {"fixture_id": "m2", "players": [
                                     {"player_id": "player:two", "goals": 1}]})
        rows = self.store.statistics_source_records(mention="player:one")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["external_id"], "m1:arsenal:stats")
        self.assertEqual(len(self.store.statistics_source_records()), 2)

    def test_talent_candidates_matches_per_player_reports(self):
        for name in ("One", "Two"):
            self.store.create_entity("player", name, {}, entity_id=f"player:{name.lower()}")
        self.store.record_source("espn", "statistics", "m1:arsenal:stats",
                                 {"fixture_id": "m1", "players": [
                                     {"player_id": "player:one", "appearances": 3,
                                      "minutes": 270, "goals": 2, "assists": 1},
                                     {"player_id": "player:two", "appearances": 3,
                                      "minutes": 200, "goals": 0, "assists": 0}]})
        engine = PlayerIntelligence(self.db)
        bulk = {c["player_id"]: c["overall"] for c in engine.talent_candidates(500)}
        for pid in ("player:one", "player:two"):
            self.assertEqual(bulk[pid], engine.report(pid)["overall"])


    def test_scouting_profiles_cached_until_write(self):
        from services.api.scouting import ScoutingEngine
        self.store.create_entity("player", "Cached One", {}, entity_id="player:cached-one")
        engine = ScoutingEngine(self.db)
        calls = []
        original = engine.store.scouting_snapshot

        def counting():
            calls.append(1)
            return original()

        engine.store.scouting_snapshot = counting
        engine.profiles()
        engine.profiles()
        self.assertEqual(len(calls), 1)
        # A catalogue write moves the fingerprint: next call re-reads.
        self.store.create_entity("player", "Cached Two", {}, entity_id="player:cached-two")
        engine.profiles()
        self.assertEqual(len(calls), 2)


    def test_health_status_cached_within_ttl(self):
        server._HEALTH_CACHE.clear()
        first = server.canonical_store_status()
        second = server.canonical_store_status()
        self.assertIs(first, second)
        self.assertIn("ready", first)

    def test_venue_location_drops_repeated_stadium_name(self):
        from services.api.seo_pages import _location_node
        node = _location_node({
            "venue": "King Fahd International Stadium",
            "venue_location": "King Fahd International Stadium, Saudi Arabia"})
        self.assertEqual(node["address"], "Saudi Arabia")
        node = _location_node({
            "venue": "Arena MRV", "venue_location": "Belo Horizonte, Brazil"})
        self.assertEqual(node["address"], "Belo Horizonte, Brazil")


class EndpointCacheTests(unittest.TestCase):
    """Hub and talent endpoints must not rebuild per request."""

    @classmethod
    def setUpClass(cls):
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        canonical = str(Path(cls._folder.name) / "canonical.db")
        CanonicalStore(canonical)
        server.CANONICAL_DB = Path(canonical)
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        server.CANONICAL_DB = cls._canonical
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls._folder.cleanup()

    def _get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as resp:
            return resp.status, resp.read()

    def test_hub_built_once_within_ttl(self):
        calls = []
        original = server.team_hub_module.build_team_hub

        def counting(connect, canonical_db, team_ref):
            calls.append(team_ref)
            return {"team": team_ref, "squad": []}

        server.team_hub_module.build_team_hub = counting
        try:
            server.APP_CACHE._local.clear()
            server.RESPONSE_CACHE.invalidate_all()
            self.assertEqual(self._get("/api/teams/arsenal/hub")[0], 200)
            server.RESPONSE_CACHE.invalidate_all()  # bypass 20 s HTTP cache
            self.assertEqual(self._get("/api/teams/arsenal/hub")[0], 200)
        finally:
            server.team_hub_module.build_team_hub = original
        self.assertEqual(calls, ["arsenal"])

    def test_talent_served_from_cache_within_ttl(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        status, _ = self._get("/api/hub/talent?min_appearances=1&limit=5")
        self.assertEqual(status, 200)
        hit = server.APP_CACHE.get("int:hub-talent:1:5")
        self.assertIsInstance(hit, dict)


if __name__ == "__main__":
    unittest.main()
