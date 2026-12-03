"""Integration: /api/search answers Arabic queries (daily audit cycle 111).

Live check 2026-12-03: /api/search?q=ارسنال and ?q=ميسي returned zero
results although the site is Arabic-first and the search overlay sends
the typed query verbatim -- the server only matched Latin stored names
against the Arabic term. Arabic queries now expand through the shipped
name maps (teams-ar.json, LEAGUE_NAMES in app.js) to the Latin names,
and the same three sources (stored matches, canonical directory,
catalogue fallback) run for each. No Arabic player-name source exists
in the repo, so Arabic player queries honestly stay empty.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-search-arabic.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-search-arabic-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402

FIXTURES = [
    {"id": "espn-ar-1", "league": "Premier League", "country": "England",
     "home": "Arsenal", "away": "Chelsea", "home_score": 2, "away_score": 0,
     "status": "FT", "minute": 90, "kickoff": "2026-11-29T17:30:00Z",
     "source": "espn", "demo": False, "events": []},
    {"id": "espn-ar-2", "league": "Serie A", "country": "Italy",
     "home": "AS Roma", "away": "AC Milan", "home_score": 1, "away_score": 1,
     "status": "FT", "minute": 90, "kickoff": "2026-11-30T19:45:00Z",
     "source": "espn", "demo": False, "events": []},
]


class SearchArabicIntegrationTests(unittest.TestCase):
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
        _canon.ensure_entity("team", "AS Roma", {"country": "Italy"},
                             entity_id="team:roma")
        _canon.ensure_entity("team", "AC Milan", {"country": "Italy"},
                             entity_id="team:milan")
        _canon.ensure_entity("league", "Premier League", {"country": "England"},
                             entity_id="league:eng.1")
        _canon.ensure_entity("league", "Serie A", {"country": "Italy"},
                             entity_id="league:ita.1")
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

    def search(self, query, kind="all"):
        qs = urllib.parse.urlencode({"q": query, "type": kind, "limit": 10})
        status, body, _ = self.get(f"/api/search?{qs}")
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def test_arabic_team_query_finds_club(self):
        data = self.search("ارسنال", "team")
        names = [item.get("name") for item in data["items"]]
        self.assertEqual(names[0], "Arsenal", data)

    def test_arabic_shortform_team_query(self):
        data = self.search("روما", "team")
        names = [item.get("name") for item in data["items"]]
        self.assertEqual(names[0], "AS Roma", data)

    def test_arabic_team_query_finds_its_matches(self):
        data = self.search("ارسنال", "all")
        teams = [i for i in data["items"] if i.get("type") == "team"]
        matches = [i for i in data["items"] if i.get("type") == "match"]
        self.assertTrue(teams, data)
        self.assertTrue(matches, data)
        self.assertEqual(teams[0].get("name"), "Arsenal", data)
        self.assertIn("espn-ar-1", [m.get("id") for m in matches], data)

    def test_arabic_league_query_finds_league(self):
        data = self.search("الدوري الإنجليزي", "league")
        names = [item.get("name") for item in data["items"]]
        self.assertEqual(names[0], "Premier League", data)

    def test_arabic_player_query_honestly_empty(self):
        # No Arabic player-name source exists in the repo; the API must
        # not invent transliterations, so «ميسي» stays empty for now.
        data = self.search("ميسي", "player")
        self.assertEqual(data["total"], 0, data)

    def test_latin_search_unchanged(self):
        data = self.search("arsenal", "team")
        names = [item.get("name") for item in data["items"]]
        self.assertEqual(names[0], "Arsenal", data)


if __name__ == "__main__":
    unittest.main()
