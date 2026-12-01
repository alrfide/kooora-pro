"""Integration: accent-insensitive matching on the remaining search surfaces
(daily audit cycle 83).

Cycle 81 folded accents in /api/search only. The same defect class lived
on three more user-facing surfaces, all with bare casefold / SQL LIKE:

* /api/catalog/teams and /api/catalog/leagues -- the legacy match-catalogue
  supplement uses SQL LIKE, which cannot fold accents, so q=Atletico
  missed 'Atlético Madrid' in the teams table (canonical already folded
  since cycle 81, so only the supplement was blind).
* /api/catalog/players -- the derived-profiles fallback filtered with
  bare casefold, so q=Andre missed 'André Gomes'.
* /api/matches?q=... and /api/scouting/players?q=... -- both filtered
  with bare casefold, so q=Atletico / q=Mbappe missed accented names.

The fix folds accents in Python (services/api/textutil.py) at each site,
mirroring the cycle-81 pattern: the catalogue LIKE fallback scans the
small table in Python only when LIKE returns nothing, so exact-match
behaviour is unchanged.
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
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-catalog-accent.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-catalog-accent-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import db as primary_db  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402

ACCENT_FIXTURE = {
    "id": "espn-accent-1", "league": "La Liga", "country": "Spain",
    "home": "Atlético Madrid", "away": "Real Madrid", "home_score": 1, "away_score": 1,
    "status": "FT", "minute": 90, "kickoff": "2026-11-30T20:00:00Z",
    "source": "espn", "demo": False, "events": [],
}


def _serve(cls, canonical_seed):
    cls._store = server.PRIMARY_STORE
    cls._canonical = server.CANONICAL_DB
    cls._folder = tempfile.TemporaryDirectory()
    database = str(Path(cls._folder.name) / "catalog.db")
    canonical = str(Path(cls._folder.name) / "canonical.db")
    cls.store = primary_db.PrimaryStore(database)
    with cls.store.connect() as connection:
        connection.executescript(cls.store.schema_sql())
        server.save_match(connection, ACCENT_FIXTURE, "espn")
        # An accented league name in the legacy leagues table (save_match
        # only seeds 'La Liga', which carries no accent).
        connection.execute(
            "INSERT OR IGNORE INTO leagues VALUES(?,?,?)",
            ("bra.1", "Campeonato Brasileiro Série A", "Brazil"))
    server.PRIMARY_STORE = cls.store
    server.CANONICAL_DB = Path(canonical)
    canonical_seed(canonical)
    server.APP_CACHE._local.clear()
    server.RESPONSE_CACHE.invalidate_all()
    cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    cls.port = cls.httpd.server_address[1]
    threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()


def _stop(cls):
    cls.httpd.shutdown()
    cls.httpd.server_close()
    server.PRIMARY_STORE = cls._store
    server.CANONICAL_DB = cls._canonical
    server.APP_CACHE._local.clear()
    server.RESPONSE_CACHE.invalidate_all()
    cls._folder.cleanup()


class _Base(unittest.TestCase):
    def get(self, path):
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read().decode("utf-8"), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8"), dict(exc.headers)


class CatalogMatchesAccentFoldTests(_Base):
    @classmethod
    def setUpClass(cls):
        def seed(canonical):
            canon = CanonicalStore(canonical)
            # Canonical holds 'Atlético-MG' (team) but NOT 'Atlético Madrid',
            # so the legacy teams-table row can only arrive via the folded
            # LIKE fallback -- that is exactly what this test proves.
            canon.ensure_entity("team", "Atlético-MG", {"country": "Brazil"},
                                entity_id="team:atletico-mg")
            canon.ensure_entity("league", "Campeonato Brasileiro Série A",
                                {"country": "Brazil"}, entity_id="league:bra.1")
            canon.ensure_entity("player", "Kylian Mbappé", {"country": "France"},
                                entity_id="player:kylian-mbappe")
            canon.ensure_entity("player", "Ethan Mbappé", {"country": "France"},
                                entity_id="player:ethan-mbappe")
        _serve(cls, seed)

    @classmethod
    def tearDownClass(cls):
        _stop(cls)

    def test_catalog_teams_finds_accented_without_accent(self):
        # Regression (cycle 83): /api/catalog/teams?q=Atletico missed
        # 'Atlético Madrid' -- SQL LIKE cannot fold accents.
        status, body, _ = self.get("/api/catalog/teams?q=Atletico&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("name") == "Atlético Madrid"
                            and item.get("kind") == "match-catalog"
                            for item in data["items"]), body)

    def test_catalog_teams_with_accent_still_works(self):
        q = urllib.parse.quote("Atlético")
        status, body, _ = self.get(f"/api/catalog/teams?q={q}&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("name") == "Atlético Madrid"
                            for item in data["items"]), body)

    def test_catalog_leagues_finds_accented_without_accent(self):
        status, body, _ = self.get("/api/catalog/leagues?q=Serie&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("name") == "Campeonato Brasileiro Série A"
                            and item.get("kind") == "match-catalog"
                            for item in data["items"]), body)

    def test_matches_q_finds_accented_team_without_accent(self):
        # Regression (cycle 83): /api/matches?q=Atletico filtered the
        # Atlético Madrid fixture out with bare casefold.
        status, body, _ = self.get("/api/matches?q=Atletico&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("home") == "Atlético Madrid"
                            for item in data["items"]), body)

    def test_matches_q_with_accent_still_works(self):
        q = urllib.parse.quote("Atlético")
        status, body, _ = self.get(f"/api/matches?q={q}&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("home") == "Atlético Madrid"
                            for item in data["items"]), body)

    def test_scouting_players_q_finds_accented_without_accent(self):
        # Regression (cycle 83): /api/scouting/players?q=Mbappe returned
        # [] -- bare casefold on the derived profile name.
        CanonicalStore(server.CANONICAL_DB).record_source("espn", "lineup", "m-accent:X", {
            "fixture_id": "m-accent", "team": "Paris Saint-Germain",
            "players": [{"name": "Kylian Mbappé", "position": "FW", "starter": True}]})
        status, body, _ = self.get("/api/scouting/players?q=Mbappe&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("player") == "Kylian Mbappé"
                            for item in data["items"]), body)

    def test_no_false_positives(self):
        status, body, _ = self.get("/api/catalog/teams?q=Mbappx&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["items"], [])
        status, body, _ = self.get("/api/matches?q=zzzznotfound&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["items"], [])


class CatalogPlayersAccentFoldTests(_Base):
    @classmethod
    def setUpClass(cls):
        def seed(canonical):
            # Deliberately NO canonical player entities: the derived
            # fallback in /api/catalog/players runs only when total == 0.
            canon = CanonicalStore(canonical)
            canon.ensure_entity("team", "Arsenal", {"country": "England"},
                                entity_id="team:arsenal")
            canon.record_source("espn", "lineup", "m-accent:Y", {
                "fixture_id": "m-accent", "team": "Arsenal",
                "players": [{"name": "André Gomes", "position": "MF", "starter": True}]})
        _serve(cls, seed)

    @classmethod
    def tearDownClass(cls):
        _stop(cls)

    def test_catalog_players_derived_finds_accented_without_accent(self):
        # Regression (cycle 83): /api/catalog/players?q=Andre missed
        # 'André Gomes' -- bare casefold in the derived filter.
        status, body, _ = self.get("/api/catalog/players?q=Andre&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("name") == "André Gomes"
                            for item in data["items"]), body)

    def test_catalog_players_with_accent_still_works(self):
        q = urllib.parse.quote("André")
        status, body, _ = self.get(f"/api/catalog/players?q={q}&limit=10")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(any(item.get("name") == "André Gomes"
                            for item in data["items"]), body)


if __name__ == "__main__":
    unittest.main()
