"""Integration: the British spelling ``/centre`` is an alias for the
match centre on both the legacy and the versioned API.

Root cause (verified live 2026-12-03, audit cycle 109): the UI calls
the view "MATCH CENTRE" everywhere, but ``/api/matches/<id>/centre``
and ``/api/v1/matches/<id>/centre`` both returned 404 — only the
American spelling ``/center`` was routed. Any consumer spelling it
the British way (the site's own label) got "match not found" for a
match that exists. The alias must serve the identical payload as
``/center`` on both surfaces, for window and stored matches alike,
and must still 404 unknown matches.
"""
import json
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


def _match(mid, home, away, status, kickoff, hs=None, as_=None, minute=None):
    return {"id": mid, "league": "Premier League", "country": "England",
            "home": home, "away": away, "home_score": hs, "away_score": as_,
            "status": status, "minute": minute, "kickoff": kickoff,
            "source": "espn", "demo": False, "events": []}


class MatchCentreAliasTests(unittest.TestCase):
    """Drive the real handler; window holds only the window match."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._espn_enabled = server.espn_enabled
        cls._espn_cache = dict(server.ESPN_CACHE)
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "stored.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in (
                # In the warm live window.
                _match("win-now-1", "Arsenal", "Chelsea", "1H",
                       "2026-12-03T17:30:00Z", 1, 0, 23),
                # Stored only: finished 2026-11-29, outside the window.
                _match("stored-old-1", "Arsenal", "Man City", "FT",
                       "2026-11-29T16:30:00Z", 2, 1, 90),
            ):
                server.save_match(connection, fixture, "espn")
            connection.execute(
                "INSERT INTO events(id,match_id,minute,type,detail,team,"
                "player,source) VALUES(?,?,?,?,?,?,?,?)",
                ("ev-old-1", "stored-old-1", 40, "goal", "Goal - Header",
                 "Arsenal", "Kai Havertz", "espn"))
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        CanonicalStore(canonical)
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.espn_enabled = lambda: True
        cls.window_match = _match("win-now-1", "Arsenal", "Chelsea", "1H",
                                  "2026-12-03T17:30:00Z", 1, 0, 23)
        server.ESPN_CACHE.update(at=time.time(), items=[cls.window_match],
                                 error=None)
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
        server.ESPN_CACHE.clear()
        server.ESPN_CACHE.update(cls._espn_cache)
        cls._folder.cleanup()

    def _get(self, path):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_centre_alias_serves_stored_match(self):
        status, payload = self._get("/api/matches/stored-old-1/centre")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["fixture"]["home"], "Arsenal")
        self.assertEqual(payload["fixture"]["away"], "Man City")
        self.assertEqual(
            [e["player"] for e in payload["timeline"]], ["Kai Havertz"])

    def test_centre_alias_matches_center_payload(self):
        _, centre = self._get("/api/matches/stored-old-1/centre")
        _, center = self._get("/api/matches/stored-old-1/center")
        self.assertEqual(centre, center)

    def test_centre_alias_serves_window_match(self):
        status, payload = self._get("/api/matches/win-now-1/centre")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["fixture"]["id"], "win-now-1")

    def test_centre_alias_unknown_match_still_404s(self):
        status, payload = self._get("/api/matches/nope-1/centre")
        self.assertEqual(status, 404, payload)
        self.assertEqual(payload["error"], "match not found", payload)

    def test_v1_centre_alias_serves_stored_match(self):
        status, payload = self._get("/api/v1/matches/stored-old-1/centre")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["fixture"]["home"], "Arsenal")
        self.assertEqual(
            [e["player"] for e in payload["timeline"]], ["Kai Havertz"])

    def test_v1_centre_alias_matches_v1_center_payload(self):
        _, centre = self._get("/api/v1/matches/stored-old-1/centre")
        _, center = self._get("/api/v1/matches/stored-old-1/center")
        self.assertEqual(centre, center)

    def test_v1_centre_alias_unknown_match_still_404s(self):
        status, payload = self._get("/api/v1/matches/nope-1/centre")
        self.assertEqual(status, 404, payload)
        self.assertEqual(payload["error"], "match not found", payload)


if __name__ == "__main__":
    unittest.main()
