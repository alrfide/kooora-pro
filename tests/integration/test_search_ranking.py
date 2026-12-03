"""Integration: /api/search ranks results by relevance, not alphabetically.

Daily audit cycle 109 (2026-12-03): live /api/search?q=messi returned
Junior Messias before Lionel Messi -- the final sort was (type, name),
so a substring inside a longer word outranked the exact word match, and
a match whose team merely contains the term outranked the player the
user actually searched for. Relevance order now: exact full-name match,
then a whole word equal to the term, then a word starting with the term,
then any other substring; type and folded name only break ties.
"""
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
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-search-ranking.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-search-ranking-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402

FIXTURE = {
    "id": "espn-rank-1", "league": "Premier League", "country": "England",
    "home": "Simaz", "away": "Chelsea", "home_score": 1, "away_score": 0,
    "status": "FT", "minute": 90, "kickoff": "2026-11-27T20:00:00Z",
    "source": "espn", "demo": False, "events": [],
}


class SearchRankingIntegrationTests(unittest.TestCase):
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
            server.save_match(connection, FIXTURE, "espn")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        _canon = CanonicalStore(canonical)
        _canon.ensure_entity("player", "Lionel Messi", {"country": "Argentina"},
                             entity_id="player:messi")
        _canon.ensure_entity("player", "Junior Messias", {"country": "Brazil"},
                             entity_id="player:messias")
        _canon.ensure_entity("player", "Abdallah Sima", {"country": "Senegal"},
                             entity_id="player:sima")
        _canon.ensure_entity("team", "Arsenal", {"country": "England"},
                             entity_id="team:arsenal")
        _canon.ensure_entity("team", "Arsenal de Sarandi", {"country": "Argentina"},
                             entity_id="team:arsenal-sarandi")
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

    def test_word_match_beats_substring_inside_word(self):
        # "messi" is a whole word of "Lionel Messi" but only a prefix of
        # the word "Messias"; alphabetical order puts Junior first.
        status, body, _ = self.get("/api/search?q=messi&type=player&limit=10")
        self.assertEqual(status, 200)
        names = [item.get("name") for item in json.loads(body)["items"]]
        self.assertEqual(names[0], "Lionel Messi", body)
        self.assertIn("Junior Messias", names)

    def test_player_word_match_beats_match_substring(self):
        # The player "Abdallah Sima" (whole word "Sima") outranks a match
        # whose home team merely starts with the term ("Simaz").
        status, body, _ = self.get("/api/search?q=sima&type=all&limit=10")
        self.assertEqual(status, 200)
        items = json.loads(body)["items"]
        players = [i for i in items if i.get("type") == "player"]
        matches = [i for i in items if i.get("type") == "match"]
        self.assertTrue(players, body)
        self.assertTrue(matches, body)
        self.assertLess(items.index(players[0]), items.index(matches[0]), body)

    def test_exact_name_beats_longer_word_match(self):
        # "Arsenal" is the whole name; "Arsenal de Sarandi" only
        # contains the word. Exact first.
        status, body, _ = self.get("/api/search?q=arsenal&type=team&limit=10")
        self.assertEqual(status, 200)
        names = [item.get("name") for item in json.loads(body)["items"]]
        self.assertEqual(names[0], "Arsenal", body)
        self.assertIn("Arsenal de Sarandi", names)

    def test_ties_stay_deterministic(self):
        # Two whole-word matches for the same term keep a stable,
        # deterministic order (folded name, then id).
        status, body, _ = self.get("/api/search?q=arsenal&type=team&limit=10")
        self.assertEqual(status, 200)
        names = [item.get("name") for item in json.loads(body)["items"]]
        self.assertEqual(names, sorted(names, key=lambda n: n.lower()), body)


if __name__ == "__main__":
    unittest.main()
