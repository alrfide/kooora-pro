"""Season-scoped /api/stats/top-scorers and /api/stats/top-assists
(audit cycle 117).

Live symptom 2026-12-03: both boards read every stored goal event
with no season scope, so a scorer's total could mix seasons (the
same class cycle 116 fixed for /api/stats/rankings, where the live
Bundesliga table counted 1,323 finished matches across all stored
seasons). Sima's 5 goals happened to be current-season, but nothing
in the code guaranteed that.

The fix (services/api/server.py): `season` defaults to the current
season (1 July – 30 June, from the match kickoff date, via
services.api.rankings.parse_season), `season=all` keeps the old
all-seasons behaviour, `season=YYYY` / `YYYY-YY` scopes one season,
and an unparseable value answers 400. The cache key carries the
season and the response carries a `season` field. The frontend calls
both boards with no season parameter, so the default change is what
the stats page and the league page now render: the current season's
board, not a multi-season accumulation.

NOTE on the clock: the default is computed from the real current
date, so these tests pin expectations to the season the seeded
fixtures fall in by passing an explicit `season=` where it matters
— the default path is covered by the unit tests of parse_season,
and one test below asserts the live default only counts the
2026-27 fixtures (true for any run before 2027-07-01).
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


class TopBoardsSeasonTests(unittest.TestCase):
    """Isolated store + live HTTP server, per the cycle-113 pattern."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "top-boards-season.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in (
                # 2025-26 season.
                _match("tb-2526-1", "Bundesliga", "Bayern Munich",
                       "Borussia Dortmund", "2025-08-23T16:30:00Z", 2, 1),
                # 2026-27 season.
                _match("tb-2627-1", "Bundesliga", "Borussia Dortmund",
                       "Bayer Leverkusen", "2026-08-22T16:30:00Z", 1, 0),
            ):
                server.save_match(connection, fixture, "espn")
            for event in (
                ("tb-ev-1", "tb-2526-1", 23, "goal", "",
                 "Bayern Munich", "Harry Kane", "espn"),
                ("tb-ev-2", "tb-2627-1", 55, "goal", "",
                 "Borussia Dortmund", "Serhou Guirassy", "espn"),
            ):
                connection.execute(
                    "INSERT INTO events(id,match_id,minute,type,detail,"
                    "team,player,source) VALUES(?,?,?,?,?,?,?,?)", event)
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        cls.cstore = CanonicalStore(canonical)
        # Assists live on the persisted canonical event payload, not
        # in the primary events table (see player_leaderboards).
        cls.cstore.record_source(
            "espn", "event", "tb-ev-1",
            {"id": "tb-ev-1", "assist": "Jamal Musiala"})
        cls.cstore.record_source(
            "espn", "event", "tb-ev-2",
            {"id": "tb-ev-2", "assist": "Florian Wirtz"})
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

    def _names(self, body):
        return [row["player"] for row in body["items"]]

    def test_scorers_default_is_the_current_season(self):
        # On the pre-fix code this returned both scorers.
        status, body = self._get("/api/stats/top-scorers")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("season"), "2026-27")
        self.assertEqual(self._names(body), ["Serhou Guirassy"])

    def test_scorers_season_all_counts_every_season(self):
        status, body = self._get("/api/stats/top-scorers?season=all")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("season"), "all")
        self.assertEqual(self._names(body),
                         ["Harry Kane", "Serhou Guirassy"])

    def test_scorers_explicit_season_scopes_one_season(self):
        # On the pre-fix code the season parameter was ignored.
        status, body = self._get("/api/stats/top-scorers?season=2025")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("season"), "2025-26")
        self.assertEqual(self._names(body), ["Harry Kane"])

    def test_scorers_invalid_season_returns_400(self):
        status, body = self._get("/api/stats/top-scorers?season=foo")
        self.assertEqual(status, 400)
        self.assertIn("season", body.get("error", ""))

    def test_assists_default_is_the_current_season(self):
        # On the pre-fix code this returned both assisters.
        status, body = self._get("/api/stats/top-assists")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("season"), "2026-27")
        self.assertEqual(self._names(body), ["Florian Wirtz"])

    def test_assists_season_all_counts_every_season(self):
        status, body = self._get("/api/stats/top-assists?season=all")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("season"), "all")
        self.assertEqual(self._names(body),
                         ["Florian Wirtz", "Jamal Musiala"])

    def test_assists_explicit_season_scopes_one_season(self):
        status, body = self._get("/api/stats/top-assists?season=2025")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("season"), "2025-26")
        self.assertEqual(self._names(body), ["Jamal Musiala"])

    def test_assists_invalid_season_returns_400(self):
        status, body = self._get("/api/stats/top-assists?season=foo")
        self.assertEqual(status, 400)
        self.assertIn("season", body.get("error", ""))

    def test_cache_key_carries_the_season(self):
        # The default and the all-seasons board must not share a
        # cache entry: on the pre-fix code both calls returned the
        # same (unscoped) board.
        _, default = self._get("/api/stats/top-scorers")
        _, all_seasons = self._get("/api/stats/top-scorers?season=all")
        self.assertEqual(self._names(default), ["Serhou Guirassy"])
        self.assertEqual(self._names(all_seasons),
                         ["Harry Kane", "Serhou Guirassy"])


if __name__ == "__main__":
    unittest.main()
