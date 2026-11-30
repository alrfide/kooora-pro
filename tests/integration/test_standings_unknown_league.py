"""Standings must never serve the wrong league's table (audit cycle 49).

Live symptom found 2026-11-30 by rotation (Saudi league):
GET /api/stats/standings?league=sau.1 returned HTTP 200 with the
Premier League table (league_slug eng.1, Arsenal first) while labelling
it league_filter=sau.1. ESPN's real slug for the Saudi Pro League is
ksa.1 — sau.1 returns HTTP 400 from ESPN and is not covered (see the
docstring in services/api/providers/espn.py) — and the standings
endpoint silently fell back to the first configured league for any
unresolvable value.

The fix mirrors the /api/news endpoint, which already answers
{'error': 'unknown league'} 400 for the same input: an explicit league
parameter that cannot be resolved is now a 400, and the standings
provider is never asked for another league's table. No parameter keeps
the old default (first configured league).
"""
import json
import os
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
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-standings-league.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-standings-league-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
import server  # noqa: E402


class _StubEngine:
    """Records every slug the handler asks standings for."""

    def __init__(self):
        self.requested = []

    def standings(self, slug):
        self.requested.append(slug)
        return {
            "items": [{"team": "Al Hilal", "played": 12, "won": 10,
                       "drawn": 2, "lost": 0, "gf": 30, "ga": 10,
                       "gd": 20, "points": 32}],
            "stale": False,
            "updated_at": 1796050000,
        }


class StandingsUnknownLeagueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._espn_enabled = server.espn_enabled
        cls._engine = server.ENGINE
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "standings.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        CanonicalStore(canonical)
        # Force the live-ESPN branch without touching the network:
        # the stub engine answers standings for whatever slug it gets.
        server.espn_enabled = lambda: True
        cls.stub = _StubEngine()
        server.ENGINE = cls.stub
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
        server.espn_enabled = cls._espn_enabled
        server.ENGINE = cls._engine
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls._folder.cleanup()

    def setUp(self):
        self.stub.requested.clear()
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()

    def _get(self, path):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}{path}", timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_unknown_slug_sau_returns_400_and_fetches_nothing(self):
        # On the pre-fix code this returned 200 with the Premier League
        # table (stub asked for eng.1) — the exact live symptom.
        status, body = self._get("/api/stats/standings?league=sau.1")
        self.assertEqual(status, 400)
        self.assertEqual(body.get("error"), "unknown league")
        self.assertEqual(self.stub.requested, [])

    def test_unknown_display_name_returns_400(self):
        status, body = self._get(
            "/api/stats/standings?league=Not%20A%20League")
        self.assertEqual(status, 400)
        self.assertEqual(body.get("error"), "unknown league")
        self.assertEqual(self.stub.requested, [])

    def test_known_slug_ksa_serves_saudi_table(self):
        status, body = self._get("/api/stats/standings?league=ksa.1")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_slug"), "ksa.1")
        self.assertEqual(body["items"][0]["team"], "Al Hilal")
        self.assertEqual(self.stub.requested, ["ksa.1"])

    def test_display_name_resolves_to_ksa(self):
        status, body = self._get(
            "/api/stats/standings?league=Saudi%20Pro%20League")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_slug"), "ksa.1")
        self.assertEqual(self.stub.requested, ["ksa.1"])

    def test_no_league_parameter_keeps_default(self):
        status, body = self._get("/api/stats/standings")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_slug"), "eng.1")
        self.assertEqual(self.stub.requested, ["eng.1"])


if __name__ == "__main__":
    unittest.main()
