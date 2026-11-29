"""Integration: global search overlay API + static assets."""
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
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-search-overlay.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-search-overlay-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402

REAL_FIXTURE = {
    "id": "espn-search-1", "league": "Premier League", "country": "England",
    "home": "Arsenal", "away": "Chelsea", "home_score": 2, "away_score": 1,
    "status": "FT", "minute": 90, "kickoff": "2026-11-27T20:00:00Z",
    "source": "espn", "demo": False, "events": [],
}


class SearchOverlayIntegrationTests(unittest.TestCase):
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
            server.save_match(connection, REAL_FIXTURE, "espn")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        _canon = CanonicalStore(canonical)
        # Canonical rows the overlay's team/player/league results come from.
        _canon.ensure_entity("team", "Arsenal", {"country": "England"}, entity_id="team:arsenal")
        _canon.ensure_entity("player", "Abdallah Sima", {"country": "Senegal"},
                             entity_id="player:thesportsdb:34177787")
        _canon.ensure_entity("league", "Premier League", {"country": "England"}, entity_id="league:eng.1")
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

    def get(self, path):
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read().decode("utf-8"), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8"), dict(exc.headers)

    def test_search_js_served(self):
        status, body, _ = self.get("/views/search.js")
        self.assertEqual(status, 200)
        self.assertIn("KoooraSearch", body)

    def test_search_css_served(self):
        status, body, _ = self.get("/views/search.css")
        self.assertEqual(status, 200)
        self.assertIn(".search-overlay", body)

    def test_search_api_returns_match(self):
        status, body, _ = self.get("/api/search?q=Arsenal&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["query"], "Arsenal")
        self.assertTrue(any(item.get("type") == "match" and item.get("home") == "Arsenal"
                            for item in data["items"]))

    def test_search_api_empty_result(self):
        status, body, _ = self.get("/api/search?q=zzzznotfound&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["items"], [])

    def test_search_api_returns_canonical_team(self):
        # Regression (daily audit 2026-11-29): /api/search returned zero
        # canonical results live -- GlobalDataHub is a do_GET local (later
        # branches import it in-function), so the search branch raised
        # UnboundLocalError, swallowed by its except, while matches worked.
        status, body, _ = self.get("/api/search?q=Arsenal&type=team&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("type") == "team" and item.get("id") == "team:arsenal"
                            and item.get("name") == "Arsenal" and item.get("country") == "England"
                            for item in data["items"]), body)

    def test_search_api_falls_back_to_match_catalog_team(self):
        # Regression (daily audit 2026-11-30): with canonical empty for a
        # team (degraded store, e.g. the Neon quota freeze), /api/search
        # returned [] even though the stored match catalogue holds the
        # club. Chelsea is in the fixture's teams table, not canonical.
        status, body, _ = self.get("/api/search?q=Chelsea&type=team&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("type") == "team" and item.get("name") == "Chelsea"
                            for item in data["items"]), body)

    def test_search_api_falls_back_to_match_catalog_league(self):
        # Same fallback for leagues: La Liga lives only in the stored
        # leagues table, never in canonical.
        fixture = dict(REAL_FIXTURE)
        fixture.update({"id": "espn-search-liga", "league": "La Liga",
                        "country": "Spain", "home": "Real Madrid",
                        "away": "Barcelona", "kickoff": "2026-11-27T21:00:00Z"})
        with self.store.connect() as connection:
            server.save_match(connection, fixture, "espn")
        status, body, _ = self.get("/api/search?q=Liga&type=league&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("type") == "league" and item.get("name") == "La Liga"
                            for item in data["items"]), body)

    def test_search_api_falls_back_to_derived_player(self):
        # Same fallback for players: a lineup record in canonical source
        # data, no canonical player entity -- the derived profile answers.
        from services.api.persistence import CanonicalStore
        CanonicalStore(server.CANONICAL_DB).record_source("espn", "lineup", "m-search:X", {
            "fixture_id": "m-search", "team": "Arsenal",
            "players": [{"name": "Test Striker", "position": "ST", "starter": True}]})
        status, body, _ = self.get("/api/search?q=Striker&type=player&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("type") == "player" and item.get("name") == "Test Striker"
                            for item in data["items"]), body)

    def test_search_api_returns_canonical_player(self):
        status, body, _ = self.get("/api/search?q=Sima&type=player&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("type") == "player" and item.get("name") == "Abdallah Sima"
                            for item in data["items"]), body)

    def test_search_api_all_mixes_match_and_canonical(self):
        status, body, _ = self.get("/api/search?q=Sima&type=all&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        types = {item.get("type") for item in data["items"]}
        self.assertIn("player", types, body)

    def test_search_api_validation(self):
        status, body, _ = self.get("/api/search?q=a")
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
