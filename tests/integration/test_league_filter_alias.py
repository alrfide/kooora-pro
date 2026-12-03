"""League filters must honour league_id and slugs on /api/matches,
/api/news and /api/stats/rankings (audit cycle 114).

Live symptoms found 2026-12-03 by rotation, the same silent-trap
class cycle 113 closed for /api/stats/standings:

* /api/matches?league_id=ger.1 returned 200 with 269 matches from
  La Liga / Serie A / Süper Lig — the handler only read `league`,
  so the sibling endpoints' parameter name was silently ignored.
* /api/matches?league=ger.1 returned 200 with ZERO matches: the
  filter compares against the stored display name ('Bundesliga'),
  so a slug never matches even though resolve_league knows it.
* /api/news?league_id=ger.1 returned 200 with total 1045 and
  league None — all leagues' headlines, silently unfiltered.
* /api/stats/rankings?type=team&league_id=ger.1 returned 200 with
  league_filter None and Barcelona / Real Madrid / Arsenal on top —
  all leagues, silently unfiltered; and ?league=ger.1 returned an
  EMPTY ranking because the SQL matches l.name or l.id and neither
  is 'ger.1' (stored ids are 'league:bundesliga').

The fix (services/api/server.py, three handlers, same pattern as
cycle 113): `league_id` is an alias for `league` (`league` wins
when both are present), and the value is resolved through
espn_provider.resolve_league to the canonical display name before
filtering — so slugs, names and the alias all land on the same
stored rows. Unresolvable values keep the old exact-name
comparison (no new error mode on /api/matches or /api/stats/
rankings; /api/news already answers 400 'unknown league').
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


class _Base(unittest.TestCase):
    """Isolated store + live HTTP server, per the cycle-113 pattern."""

    @classmethod
    def _start(cls, seed_matches=(), seed_events=()):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "league-alias.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in seed_matches:
                server.save_match(connection, fixture, "espn")
            for event in seed_events:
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
    def _stop(cls):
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


class MatchesLeagueFilterTests(_Base):
    @classmethod
    def setUpClass(cls):
        cls._start((
            _match("lf-ger-1", "Bundesliga", "Borussia Dortmund",
                   "Bayern Munich", "2026-12-01T17:30:00Z", 2, 1),
            _match("lf-eng-1", "Premier League", "Arsenal", "Chelsea",
                   "2026-12-01T15:00:00Z", 1, 0),
            _match("lf-ita-1", "Serie A", "Inter", "Napoli",
                   "2026-12-01T17:00:00Z", 1, 0),
        ))

    @classmethod
    def tearDownClass(cls):
        cls._stop()

    def _ids(self, path):
        status, body = self._get(path)
        self.assertEqual(status, 200, path)
        return {item["id"] for item in body["items"]}

    def test_league_id_alias_serves_only_bundesliga(self):
        # On the pre-fix code this returned all three matches.
        self.assertEqual(
            self._ids("/api/matches?league_id=ger.1&limit=250"),
            {"lf-ger-1"})

    def test_league_slug_resolves_to_display_name(self):
        # On the pre-fix code this returned zero matches: the stored
        # league is the display name, so a slug never matched.
        self.assertEqual(
            self._ids("/api/matches?league=ger.1&limit=250"),
            {"lf-ger-1"})

    def test_league_name_still_works(self):
        self.assertEqual(
            self._ids("/api/matches?league=Bundesliga&limit=250"),
            {"lf-ger-1"})

    def test_league_wins_when_both_parameters_present(self):
        self.assertEqual(
            self._ids("/api/matches?league=Serie%20A"
                      "&league_id=ger.1&limit=250"),
            {"lf-ita-1"})

    def test_empty_league_falls_back_to_league_id(self):
        self.assertEqual(
            self._ids("/api/matches?league=&league_id=ita.1&limit=250"),
            {"lf-ita-1"})

    def test_unknown_league_matches_nothing(self):
        self.assertEqual(
            self._ids("/api/matches?league=sau.1&limit=250"), set())


class _StubNewsEngine:
    """Records every slug the handler asks news for."""

    def __init__(self):
        self.requested = []

    def news_for_leagues(self, slugs, limit=50, provider="espn"):
        self.requested.append(list(slugs))
        return {
            "leagues": {slug: {"items": [{
                "headline": f"{slug} headline",
                "link": f"https://example.invalid/{slug}",
                "published": "2026-12-03T07:00:00Z"}],
                "updated_at": 1796050000, "stale": False}
                for slug in slugs},
            "failures": 0, "updated_at": 1796050000, "stale": False,
        }


class NewsLeagueIdAliasTests(_Base):
    @classmethod
    def setUpClass(cls):
        cls._espn_enabled = server.espn_enabled
        cls._engine = server.ENGINE
        cls._start(())
        server.espn_enabled = lambda: True
        cls.stub = _StubNewsEngine()
        server.ENGINE = cls.stub

    @classmethod
    def tearDownClass(cls):
        server.espn_enabled = cls._espn_enabled
        server.ENGINE = cls._engine
        cls._stop()

    def setUp(self):
        super().setUp()
        self.stub.requested.clear()

    def test_league_id_alias_serves_german_news_only(self):
        # On the pre-fix code this asked for all 22 leagues and
        # answered league None with 22 headlines.
        status, body = self._get("/api/news?league_id=ger.1&limit=5")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league"), "Bundesliga")
        self.assertEqual(self.stub.requested, [["ger.1"]])
        self.assertEqual(len(body["items"]), 1)

    def test_league_id_unknown_slug_returns_400(self):
        # On the pre-fix code this returned 200 with all leagues.
        status, body = self._get("/api/news?league_id=sau.1")
        self.assertEqual(status, 400)
        self.assertEqual(body.get("error"), "unknown league")
        self.assertEqual(self.stub.requested, [])

    def test_league_wins_when_both_parameters_present(self):
        status, body = self._get(
            "/api/news?league=esp.1&league_id=ger.1&limit=5")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league"), "La Liga")
        self.assertEqual(self.stub.requested, [["esp.1"]])


class RankingsLeagueFilterTests(_Base):
    @classmethod
    def setUpClass(cls):
        cls._start((
            _match("lf-ger-1", "Bundesliga", "Borussia Dortmund",
                   "Bayern Munich", "2026-12-01T17:30:00Z", 2, 1),
            _match("lf-eng-1", "Premier League", "Arsenal", "Chelsea",
                   "2026-12-01T15:00:00Z", 1, 0),
            _match("lf-ita-1", "Serie A", "Inter", "Napoli",
                   "2026-12-01T17:00:00Z", 1, 0),
        ), (
            ("ev-1", "lf-ger-1", 23, "goal", "", "Bayern Munich",
             "Harry Kane", "espn"),
            ("ev-2", "lf-eng-1", 55, "goal", "", "Arsenal",
             "Bukayo Saka", "espn"),
        ))

    @classmethod
    def tearDownClass(cls):
        cls._stop()

    def test_league_id_alias_filters_team_ranking(self):
        # On the pre-fix code this returned all six teams with
        # league_filter None.
        status, body = self._get(
            "/api/stats/rankings?type=team&league_id=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_filter"), "Bundesliga")
        self.assertEqual(
            {row["team"] for row in body["items"]},
            {"Borussia Dortmund", "Bayern Munich"})

    def test_league_slug_resolves_for_team_ranking(self):
        # On the pre-fix code this returned an EMPTY ranking: the
        # SQL matches l.name or l.id and neither is 'ger.1'.
        status, body = self._get(
            "/api/stats/rankings?type=team&league=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual(
            {row["team"] for row in body["items"]},
            {"Borussia Dortmund", "Bayern Munich"})

    def test_league_name_still_works(self):
        status, body = self._get(
            "/api/stats/rankings?type=team&league=Bundesliga")
        self.assertEqual(status, 200)
        self.assertEqual(
            {row["team"] for row in body["items"]},
            {"Borussia Dortmund", "Bayern Munich"})

    def test_league_id_alias_filters_player_ranking(self):
        # On the pre-fix code this returned both scorers.
        status, body = self._get(
            "/api/stats/rankings?type=player&metric=goals"
            "&league_id=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual(
            [row["player"] for row in body["items"]], ["Harry Kane"])

    def test_no_parameter_keeps_unfiltered_ranking(self):
        status, body = self._get("/api/stats/rankings?type=team")
        self.assertEqual(status, 200)
        self.assertIsNone(body.get("league_filter"))
        self.assertEqual(len(body["items"]), 6)


if __name__ == "__main__":
    unittest.main()
