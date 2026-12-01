"""Integration: accent-insensitive search (daily audit cycle 81).

A user typing 'Mbappe' (no accent) must find 'Kylian Mbappé': most users
type names without diacritics. SQL LIKE/ILIKE cannot fold accents
portably, so the fix folds in Python (services/api/textutil.py) at every
matching site of /api/search -- canonical entities, the match-catalogue
fallback, derived players, and match text.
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
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-search-accent.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-search-accent-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402
from services.api.textutil import fold_accents, folded_contains  # noqa: E402

ACCENT_FIXTURE = {
    "id": "espn-accent-1", "league": "La Liga", "country": "Spain",
    "home": "Atlético Madrid", "away": "Real Madrid", "home_score": 1, "away_score": 1,
    "status": "FT", "minute": 90, "kickoff": "2026-11-30T20:00:00Z",
    "source": "espn", "demo": False, "events": [],
}


class FoldAccentsTests(unittest.TestCase):
    def test_fold_strips_diacritics_and_casefolds(self):
        self.assertEqual(fold_accents("Mbappé"), "mbappe")
        self.assertEqual(fold_accents("Atlético-MG"), "atletico-mg")
        self.assertEqual(fold_accents("Sima"), "sima")
        self.assertEqual(fold_accents("Ñandú"), "nandu")
        self.assertEqual(fold_accents(""), "")

    def test_folded_contains(self):
        self.assertTrue(folded_contains("Kylian Mbappé", "Mbappe"))
        self.assertTrue(folded_contains("Atlético Madrid", "atletico"))
        self.assertFalse(folded_contains("Kylian Mbappé", "Mbappx"))


class SearchAccentFoldIntegrationTests(unittest.TestCase):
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
            server.save_match(connection, ACCENT_FIXTURE, "espn")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        _canon = CanonicalStore(canonical)
        # Canonical rows with diacritics in their display names.
        _canon.ensure_entity("player", "Kylian Mbappé", {"country": "France"},
                             entity_id="player:kylian-mbappe")
        _canon.ensure_entity("player", "Ethan Mbappé", {"country": "France"},
                             entity_id="player:ethan-mbappe")
        _canon.ensure_entity("team", "Atlético-MG", {"country": "Brazil"},
                             entity_id="team:atletico-mg")
        _canon.ensure_entity("league", "Campeonato Brasileiro Série A", {"country": "Brazil"},
                             entity_id="league:bra.1")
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

    def test_player_search_finds_accented_name_without_accent(self):
        # Regression (daily audit cycle 81): /api/search?q=Mbappe returned
        # [] although canonical holds 'Kylian Mbappé' -- SQL LIKE cannot
        # fold accents, so the folded pass in search_entities must answer.
        status, body, _ = self.get("/api/search?q=Mbappe&type=player&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        names = {item.get("name") for item in data["items"]}
        self.assertIn("Kylian Mbappé", names, body)
        self.assertIn("Ethan Mbappé", names, body)

    def test_player_search_with_accent_still_works(self):
        q = urllib.parse.quote("Mbappé")
        status, body, _ = self.get(f"/api/search?q={q}&type=player&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        names = {item.get("name") for item in data["items"]}
        self.assertIn("Kylian Mbappé", names, body)

    def test_team_search_finds_accented_name_without_accent(self):
        status, body, _ = self.get("/api/search?q=Atletico&type=team&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("type") == "team" and item.get("name") == "Atlético-MG"
                            for item in data["items"]), body)

    def test_league_search_finds_accented_name_without_accent(self):
        status, body, _ = self.get("/api/search?q=Serie&type=league&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("type") == "league"
                            and item.get("name") == "Campeonato Brasileiro Série A"
                            for item in data["items"]), body)

    def test_match_search_finds_accented_team_without_accent(self):
        status, body, _ = self.get("/api/search?q=Atletico&type=match&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("type") == "match" and item.get("home") == "Atlético Madrid"
                            for item in data["items"]), body)

    def test_derived_player_fallback_folds_accents(self):
        # Same gap in the derived-players fallback: 'André Gomes' lives
        # only in a stored lineup, no canonical entity -- the folded
        # comparison must find him for q=Andre.
        from services.api.persistence import CanonicalStore
        CanonicalStore(server.CANONICAL_DB).record_source("espn", "lineup", "m-accent:X", {
            "fixture_id": "m-accent", "team": "Arsenal",
            "players": [{"name": "André Gomes", "position": "MF", "starter": True}]})
        status, body, _ = self.get("/api/search?q=Andre&type=player&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("type") == "player" and item.get("name") == "André Gomes"
                            for item in data["items"]), body)

    def test_search_no_false_positives(self):
        status, body, _ = self.get("/api/search?q=Mbappx&type=player&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["items"], [])
        status, body, _ = self.get("/api/search?q=zzzznotfound&type=player&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["items"], [])


if __name__ == "__main__":
    unittest.main()
