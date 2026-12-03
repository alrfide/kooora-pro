"""Integration: /api/matches?status=<group> must resolve status groups.

Root cause (verified live 2026-12-03, audit cycle 104): the matches
endpoint filtered ``status`` by exact equality only, so the most
natural value — ``?status=live`` — returned zero items even while
live matches (statuses '1H'/'2H'/'HT'/'ET') were on the site; no
stored match ever carries the literal status 'LIVE'. The frontend
never hit this (it filters client-side via LIVE_STATUSES), but any
API consumer asking for the live window got an empty list. The fix
maps the group names the frontend already uses — live / finished /
results / upcoming — onto the same status sets as app.js
(LIVE_STATUSES / FINISHED_STATUSES), while exact statuses
('FT', 'HT', 'NS', ...) keep their previous exact-match behaviour.
"""
import http.client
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
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
import server  # noqa: E402


def _match(mid, home, away, status, kickoff, hs=None, as_=None, minute=None):
    return {"id": mid, "league": "Premier League", "country": "England",
            "home": home, "away": away, "home_score": hs, "away_score": as_,
            "status": status, "minute": minute, "kickoff": kickoff,
            "source": "espn", "demo": False, "events": []}


class MatchStatusGroupTests(unittest.TestCase):
    """Drive the real handler with a deterministic, isolated store."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "status.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in (
                _match("st-live-1h", "Arsenal", "Chelsea", "1H",
                       "2026-12-03T17:30:00Z", 1, 0, 23),
                _match("st-live-ht", "Liverpool", "Everton", "HT",
                       "2026-12-03T17:30:00Z", 0, 0, 45),
                _match("st-live-2h", "Man City", "Spurs", "2H",
                       "2026-12-03T17:00:00Z", 2, 1, 67),
                _match("st-fin-ft", "Newcastle", "Brighton", "FT",
                       "2026-12-03T15:00:00Z", 3, 1, 90),
                _match("st-fin-pen", "Leeds", "West Ham", "PEN",
                       "2026-12-03T15:00:00Z", 2, 2, 120),
                _match("st-up-ns", "Aston Villa", "Fulham", "NS",
                       "2026-12-03T20:00:00Z"),
            ):
                server.save_match(connection, fixture, "espn")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        CanonicalStore(canonical)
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
        cls._folder.cleanup()

    def _get_ids(self, path):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                self.assertEqual(response.status, 200, f"{path}")
                payload = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            self.fail(f"{path} -> HTTP {exc.code}: {exc.read()[:200]!r}")
        return {item["id"] for item in payload["items"]}

    def test_status_live_returns_all_live_matches(self):
        self.assertEqual(
            self._get_ids("/api/matches?status=live&limit=250"),
            {"st-live-1h", "st-live-ht", "st-live-2h"})

    def test_status_group_is_case_insensitive(self):
        self.assertEqual(
            self._get_ids("/api/matches?status=Live&limit=250"),
            {"st-live-1h", "st-live-ht", "st-live-2h"})

    def test_status_finished_and_results_return_finished_matches(self):
        expected = {"st-fin-ft", "st-fin-pen"}
        self.assertEqual(
            self._get_ids("/api/matches?status=finished&limit=250"), expected)
        self.assertEqual(
            self._get_ids("/api/matches?status=results&limit=250"), expected)

    def test_status_upcoming_returns_not_yet_played(self):
        self.assertEqual(
            self._get_ids("/api/matches?status=upcoming&limit=250"),
            {"st-up-ns"})

    def test_exact_status_still_matches_exactly(self):
        self.assertEqual(
            self._get_ids("/api/matches?status=FT&limit=250"), {"st-fin-ft"})
        self.assertEqual(
            self._get_ids("/api/matches?status=HT&limit=250"), {"st-live-ht"})
        self.assertEqual(
            self._get_ids("/api/matches?status=NS&limit=250"), {"st-up-ns"})

    def test_unknown_status_matches_nothing(self):
        self.assertEqual(
            self._get_ids("/api/matches?status=zzz&limit=250"), set())


if __name__ == "__main__":
    unittest.main()
