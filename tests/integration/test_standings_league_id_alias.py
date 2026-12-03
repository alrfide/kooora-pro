"""Standings must honour league_id as an alias for league (audit cycle 113).

Live symptom found 2026-12-03 by rotation:
GET /api/stats/standings?league_id=ger.1 returned HTTP 200 with the
Premier League table (league_slug eng.1, Arsenal first). The handler
only read the `league` query parameter, so the sibling endpoints'
parameter name `league_id` (used by /api/predictions/*, /api/hub/* and
by the audit rotation itself in cycles 106/109/111/112) was silently
ignored and the request fell back to the first configured league.

That is the same silent-wrong-table trap the cycle-49 fix closed for
an unresolvable `league` value: a caller that names the league gets a
different league's table with no error. The frontend and the smoke
both use `league` and were unaffected; the fix accepts `league_id` as
an alias (`league` wins when both are present) on both the live-ESPN
branch and the locally-recorded-results fallback, which share the one
`league` variable.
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
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-standings-alias.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-standings-alias-canonical.db"))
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
            "items": [{"team": "Borussia Dortmund", "played": 13, "won": 8,
                       "drawn": 0, "lost": 5, "gf": 24, "ga": 18,
                       "gd": 6, "points": 24}],
            "stale": False,
            "updated_at": 1796050000,
        }


class StandingsLeagueIdAliasTests(unittest.TestCase):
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

    def test_league_id_alias_serves_german_table(self):
        # On the pre-fix code this returned 200 with league_slug eng.1
        # (stub asked for eng.1) — the exact live symptom.
        status, body = self._get("/api/stats/standings?league_id=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_slug"), "ger.1")
        self.assertEqual(self.stub.requested, ["ger.1"])

    def test_league_id_unknown_slug_returns_400(self):
        status, body = self._get("/api/stats/standings?league_id=sau.1")
        self.assertEqual(status, 400)
        self.assertEqual(body.get("error"), "unknown league")
        self.assertEqual(self.stub.requested, [])

    def test_league_wins_when_both_parameters_present(self):
        status, body = self._get(
            "/api/stats/standings?league=esp.1&league_id=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_slug"), "esp.1")
        self.assertEqual(self.stub.requested, ["esp.1"])

    def test_empty_league_falls_back_to_league_id(self):
        status, body = self._get(
            "/api/stats/standings?league=&league_id=ita.1")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_slug"), "ita.1")
        self.assertEqual(self.stub.requested, ["ita.1"])

    def test_no_parameter_keeps_default(self):
        status, body = self._get("/api/stats/standings")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_slug"), "eng.1")
        self.assertEqual(self.stub.requested, ["eng.1"])


if __name__ == "__main__":
    unittest.main()
