"""Integration: match detail endpoints must serve stored matches that
have fallen out of the live provider window.

Root cause (verified live 2026-12-03, audit cycle 105): the detail,
centre, head-to-head and analytics handlers resolved the fixture only
from ``Handler.matches()`` — the live ESPN window cache. A stored
match older than the window (e.g. Arsenal vs Man City, 2026-11-29,
four days old) therefore returned ``{'error': 'match not found'}``
from ``/api/matches/<id>``, ``/center`` and ``/h2h`` even though the
store holds its fixture, events, lineups and statistics, the SEO page
``/match/<id>`` renders 200 from the same store, and club hubs link
to it in their results. Clicking any result older than ~2 days opened
a centre that could never load. The fix falls back to the stored
match payload when the window does not hold the id.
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


class StoredMatchDetailTests(unittest.TestCase):
    """Drive the real handler with a warm window that lacks the match."""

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
                # Earlier meeting of the same pair, for the h2h sample.
                _match("stored-old-2", "Arsenal", "Man City", "FT",
                       "2026-05-10T16:30:00Z", 3, 1, 90),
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
        # Warm the live window with ONLY the window match, as the live
        # site has it once the 30-minute tick has moved on.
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

    def test_detail_serves_stored_match_outside_window(self):
        status, payload = self._get("/api/matches/stored-old-1")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["item"]["id"], "stored-old-1")
        self.assertEqual(payload["item"]["home_score"], 2)
        self.assertEqual(payload["item"]["away_score"], 1)
        self.assertEqual(len(payload["item"]["events"]), 1)
        self.assertEqual(payload["item"]["events"][0]["player"],
                         "Kai Havertz")

    def test_centre_serves_stored_match_outside_window(self):
        status, payload = self._get("/api/matches/stored-old-1/center")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["fixture"]["home"], "Arsenal")
        self.assertEqual(payload["fixture"]["away"], "Man City")
        self.assertIn("availability", payload)
        self.assertEqual(
            [e["player"] for e in payload["timeline"]], ["Kai Havertz"])

    def test_h2h_serves_stored_match_outside_window(self):
        status, payload = self._get("/api/matches/stored-old-1/h2h")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["fixture_id"], "stored-old-1")
        self.assertEqual(payload["completed_matches"], 1)
        self.assertEqual(payload["summary"]["home_team_wins"], 1)
        self.assertEqual(len(payload["recent"]), 1)

    def test_analytics_lookup_passes_for_stored_match(self):
        # No persisted statistics exist for the fixture, so the honest
        # answer is "no persisted statistics" — not "match not found".
        # That distinction proves the stored fallback resolved the id.
        status, payload = self._get(
            "/api/analytics/match?match=stored-old-1")
        self.assertEqual(status, 404, payload)
        self.assertEqual(payload["error"],
                         "no persisted statistics for this match")

    def test_window_match_still_resolves(self):
        status, payload = self._get("/api/matches/win-now-1")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["item"]["id"], "win-now-1")
        status, payload = self._get("/api/matches/win-now-1/center")
        self.assertEqual(status, 200, payload)

    def test_unknown_match_still_404s(self):
        for path in ("/api/matches/nope-1",
                     "/api/matches/nope-1/center",
                     "/api/matches/nope-1/h2h"):
            status, payload = self._get(path)
            self.assertEqual(status, 404, path)
            self.assertEqual(payload["error"], "match not found", path)
        status, payload = self._get("/api/analytics/match?match=nope-1")
        self.assertEqual(status, 404, payload)
        self.assertEqual(payload["error"], "match not found", payload)


if __name__ == "__main__":
    unittest.main()
