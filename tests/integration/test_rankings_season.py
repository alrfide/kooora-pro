"""Season-scoped /api/stats/rankings (audit cycle 116).

Live symptom 2026-12-03: /api/stats/rankings?type=team&league=ger.1
counted 1,323 finished matches across all stored seasons (Bayern
136 played / 314 points; duplicate spellings as separate rows),
while the live standings show 18 teams in the current season.

The fix (services/api/rankings.py + services/api/server.py):
`season` defaults to the current season (1 July – 30 June, from
the kickoff date), `season=all` keeps the old all-seasons
behaviour, `season=YYYY` / `YYYY-YY` scopes one season, and an
unparseable value answers 400. Both kinds (team and player) are
scoped through the same kickoff filter; the cache key carries the
season so the three spellings share nothing by accident.

NOTE on the clock: the default is computed from the real current
date, so these tests pin expectations to the season the seeded
fixtures fall in by passing an explicit `season=` — the default
path is covered by the unit tests with an injected date, and one
test below asserts the live default only counts the 2026-27
fixtures (true for any run before 2027-07-01).
"""
import json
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


def _match(mid, league, home, away, kickoff, hs=None, as_=None):
    return {"id": mid, "league": league, "country": "Germany",
            "home": home, "away": away, "home_score": hs,
            "away_score": as_, "status": "FT", "minute": 90,
            "kickoff": kickoff, "source": "espn", "demo": False,
            "events": []}


class RankingsSeasonTests(unittest.TestCase):
    """Isolated store + live HTTP server, per the cycle-113 pattern."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "rankings-season.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in (
                # 2025-26 season.
                _match("rs-2526-1", "Bundesliga", "Bayern Munich",
                       "Borussia Dortmund", "2025-08-23T16:30:00Z", 2, 1),
                # 2026-27 season.
                _match("rs-2627-1", "Bundesliga", "Borussia Dortmund",
                       "Bayer Leverkusen", "2026-08-22T16:30:00Z", 1, 0),
                _match("rs-2627-2", "Bundesliga", "Bayern Munich",
                       "RB Leipzig", "2026-08-23T16:30:00Z", 3, 0),
            ):
                server.save_match(connection, fixture, "espn")
            for event in (
                ("rs-ev-1", "rs-2526-1", 23, "goal", "",
                 "Bayern Munich", "Harry Kane", "espn"),
                ("rs-ev-2", "rs-2627-1", 55, "goal", "",
                 "Borussia Dortmund", "Serhou Guirassy", "espn"),
            ):
                connection.execute(
                    "INSERT INTO events(id,match_id,minute,type,detail,"
                    "team,player,source) VALUES(?,?,?,?,?,?,?,?)", event)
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
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls._folder.cleanup()

    def setUp(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()

    def _get(self, path):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}{path}",
                    timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_default_is_the_current_season(self):
        # On the pre-fix code this counted all 3 matches (4 teams).
        status, body = self._get(
            "/api/stats/rankings?type=team&league=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("season"), "2026-27")
        self.assertEqual(body.get("matches_counted"), 2)
        self.assertEqual(
            {row["team"] for row in body["items"]},
            {"Borussia Dortmund", "Bayer Leverkusen",
             "Bayern Munich", "RB Leipzig"})

    def test_season_all_counts_every_season(self):
        status, body = self._get(
            "/api/stats/rankings?type=team&league=ger.1&season=all")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("season"), "all")
        self.assertEqual(body.get("matches_counted"), 3)
        self.assertEqual(
            {row["team"] for row in body["items"]},
            {"Bayern Munich", "Borussia Dortmund",
             "Bayer Leverkusen", "RB Leipzig"})
        bayern = next(r for r in body["items"]
                      if r["team"] == "Bayern Munich")
        self.assertEqual(bayern["played"], 2)
        self.assertEqual(bayern["points"], 6)

    def test_explicit_season_scopes_one_season(self):
        # On the pre-fix code the season parameter was ignored: all
        # three matches were counted for either value.
        for param, label, counted in (
                ("2025", "2025-26", 1), ("2026-27", "2026-27", 2)):
            status, body = self._get(
                "/api/stats/rankings?type=team&league=ger.1"
                f"&season={param}")
            self.assertEqual(status, 200, param)
            self.assertEqual(body.get("season"), label, param)
            self.assertEqual(body.get("matches_counted"), counted, param)

    def test_player_ranking_is_scoped_too(self):
        # On the pre-fix code both scorers were returned for the
        # default and for season=2025 alike.
        status, body = self._get(
            "/api/stats/rankings?type=player&metric=goals"
            "&league=ger.1&season=2025")
        self.assertEqual(status, 200)
        self.assertEqual([row["player"] for row in body["items"]],
                         ["Harry Kane"])
        status, body = self._get(
            "/api/stats/rankings?type=player&metric=goals"
            "&league=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual([row["player"] for row in body["items"]],
                         ["Serhou Guirassy"])

    def test_invalid_season_returns_400(self):
        # On the pre-fix code this returned 200 with the unfiltered
        # ranking: the parameter did not exist.
        status, body = self._get(
            "/api/stats/rankings?type=team&season=foo")
        self.assertEqual(status, 400)
        self.assertIn("season", body.get("error", ""))


if __name__ == "__main__":
    unittest.main()
