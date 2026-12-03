"""Predictions and Elo must honour `league` and slugs, not only the
stored league id (audit cycle 115).

Live symptoms found 2026-12-03 by rotation — the reverse of the
trap cycles 113/114 closed for standings/matches/news/rankings,
where `league_id` was the ignored name. Here `league` is the
ignored name, and the slug matches nothing either:

* /api/predictions/evaluate?league=ger.1 returned 200 with
  league_id null and 7,124 test predictions — the all-leagues
  evaluation, silently unfiltered, for a caller that asked for
  the Bundesliga.
* /api/predictions/evaluate?league_id=ger.1 returned 200 with
  league_id 'ger.1', 0 test predictions and metrics null — the
  slug never equals the stored id ('league:bundesliga'), so the
  evaluation is silently empty.
* /api/ratings/elo?league=ger.1 returned the all-leagues table
  (Bayern, Barcelona, Inter on top); ?league_id=ger.1 returned
  an empty table (teams 0); only the internal stored id
  ?league_id=league:bundesliga served the Bundesliga table.

The fix (services/api/server.py, two handler blocks, same pattern
as cycles 113/114): `league` is an alias for `league_id` (`league`
wins when both are present; empty falls back), and the value is
resolved through espn_provider.resolve_league to the stored id
'league:<canonical-name>' — so slugs, display names and stored
ids all land on the same stored rows. Unresolvable values keep
the old exact comparison (no new error mode).

Out of scope, documented: /api/hub/* names the same filter but
its league_id is a *canonical* league entity id, and in sqlite
mode the canonical store holds no league entities at all
(hub/players?league_id=league:bundesliga returns total 0, and
hub/teams ignores league_id entirely and returns all teams).
Resolving a league name there needs canonical league entities
plus team-to-league links — a data-model job, not a parameter
alias — so the hub is left untouched here. Resolved in audit
cycle 118 (tests/integration/test_hub_league_filter.py): the hub
derives team-to-league links from stored matches and seeds
canonical league entities from the primary leagues table.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
import server  # noqa: E402

GER_TEAMS = ["Borussia Dortmund", "Bayern Munich",
             "Bayer Leverkusen", "RB Leipzig"]
ENG_TEAMS = ["Arsenal", "Chelsea", "Liverpool", "Manchester City"]
SCORES = [(2, 1), (1, 1), (3, 0), (0, 2), (1, 0)]


def _seed_matches():
    """20 finished Bundesliga + 20 finished Premier League matches,
    round-robin so every team has 10 appearances per league."""
    base = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    fixtures = []
    for league, teams, tag, hour in (
            ("Bundesliga", GER_TEAMS, "ger", 12),
            ("Premier League", ENG_TEAMS, "eng", 15)):
        for i in range(20):
            home, away = teams[i % 4], teams[(i + 1) % 4]
            hs, aws = SCORES[i % len(SCORES)]
            kickoff = base + timedelta(days=i, hours=hour - 12)
            fixtures.append({
                "id": f"px-{tag}-{i:02d}", "league": league,
                "country": "Germany" if tag == "ger" else "England",
                "home": home, "away": away, "home_score": hs,
                "away_score": aws, "status": "FT", "minute": 90,
                "kickoff": kickoff.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "source": "espn", "demo": False, "events": []})
    return fixtures


class _Base(unittest.TestCase):
    """Isolated store + live HTTP server, per the cycle-113 pattern."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "pred-elo-alias.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in _seed_matches():
                server.save_match(connection, fixture, "espn")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        CanonicalStore(canonical)
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.ENGINE.cache.invalidate("evaluation")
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
        server.ENGINE.cache.invalidate("evaluation")
        cls._folder.cleanup()

    def setUp(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.ENGINE.cache.invalidate("evaluation")

    def _get(self, path):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}{path}",
                    timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))


class EvaluateLeagueAliasTests(_Base):
    def test_league_slug_equals_stored_id_result(self):
        # On the pre-fix code this returned the all-leagues evaluation
        # (28 test predictions, league_id null) — the exact live symptom.
        status, body = self._get(
            "/api/predictions/evaluate?league=ger.1&min_train=12")
        self.assertEqual(status, 200)
        _, stored = self._get(
            "/api/predictions/evaluate?league_id=league:bundesliga"
            "&min_train=12")
        self.assertEqual(body.get("league_id"), "league:bundesliga")
        self.assertEqual(body.get("test_predictions"),
                         stored.get("test_predictions"))
        self.assertEqual(body.get("test_predictions"), 8)
        self.assertIsNotNone(body.get("metrics"))

    def test_league_id_slug_resolves_instead_of_empty(self):
        # On the pre-fix code this returned 0 test predictions with
        # metrics null — the slug matched no stored id.
        status, body = self._get(
            "/api/predictions/evaluate?league_id=ger.1&min_train=12")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_id"), "league:bundesliga")
        self.assertEqual(body.get("test_predictions"), 8)
        self.assertIsNotNone(body.get("metrics"))

    def test_league_display_name_resolves(self):
        status, body = self._get(
            "/api/predictions/evaluate?league=Bundesliga&min_train=12")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_id"), "league:bundesliga")
        self.assertEqual(body.get("test_predictions"), 8)

    def test_league_wins_when_both_parameters_present(self):
        status, body = self._get(
            "/api/predictions/evaluate?league=esp.1&league_id=ger.1"
            "&min_train=12")
        self.assertEqual(status, 200)
        # La Liga has no seeded matches, so the resolved filter is
        # empty — but it must be the *league* value that resolved,
        # not the ignored league_id.
        self.assertEqual(body.get("league_id"), "league:la-liga")
        self.assertEqual(body.get("test_predictions"), 0)

    def test_empty_league_falls_back_to_league_id(self):
        status, body = self._get(
            "/api/predictions/evaluate?league=&league_id=ger.1"
            "&min_train=12")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_id"), "league:bundesliga")
        self.assertEqual(body.get("test_predictions"), 8)

    def test_no_parameter_keeps_all_leagues(self):
        status, body = self._get("/api/predictions/evaluate?min_train=12")
        self.assertEqual(status, 200)
        self.assertIsNone(body.get("league_id"))
        self.assertEqual(body.get("test_predictions"), 28)

    def test_unresolvable_value_keeps_old_exact_comparison(self):
        # No new error mode: a value resolve_league cannot map keeps
        # the old exact match against the stored id, i.e. an empty
        # evaluation — the same as an unknown stored id before.
        status, body = self._get(
            "/api/predictions/evaluate?league_id=xyz&min_train=12")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_id"), "xyz")
        self.assertEqual(body.get("test_predictions"), 0)
        self.assertIsNone(body.get("metrics"))


class CompareLeagueAliasTests(_Base):
    def test_compare_league_slug_matches_stored_id(self):
        status, body = self._get(
            "/api/predictions/compare?league=ger.1&min_train=12")
        self.assertEqual(status, 200)
        _, stored = self._get(
            "/api/predictions/compare?league_id=league:bundesliga"
            "&min_train=12")
        self.assertEqual(body.get("league_id"), "league:bundesliga")
        self.assertEqual(body.get("test_predictions"),
                         stored.get("test_predictions"))
        self.assertEqual(body.get("test_predictions"), 8)


class EloLeagueAliasTests(_Base):
    def test_elo_league_slug_serves_german_table_only(self):
        # On the pre-fix code this returned the all-leagues table
        # (8 teams, Arsenal included) — the exact live symptom.
        status, body = self._get("/api/ratings/elo?league=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_id"), "league:bundesliga")
        self.assertEqual(body.get("teams"), 4)
        self.assertEqual(
            {item["team_id"] for item in body.get("items", [])},
            {"team:borussia-dortmund", "team:bayern-munich",
             "team:bayer-leverkusen", "team:rb-leipzig"})

    def test_elo_league_id_slug_resolves_instead_of_empty(self):
        # On the pre-fix code this returned teams 0, items [].
        status, body = self._get("/api/ratings/elo?league_id=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_id"), "league:bundesliga")
        self.assertEqual(body.get("teams"), 4)

    def test_elo_league_wins_when_both_present(self):
        status, body = self._get(
            "/api/ratings/elo?league=eng.1&league_id=ger.1")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("league_id"), "league:premier-league")
        self.assertEqual(body.get("teams"), 4)
        self.assertEqual(
            {item["team_id"] for item in body.get("items", [])},
            {"team:arsenal", "team:chelsea", "team:liverpool",
             "team:manchester-city"})

    def test_elo_no_parameter_keeps_all_leagues(self):
        status, body = self._get("/api/ratings/elo")
        self.assertEqual(status, 200)
        self.assertIsNone(body.get("league_id"))
        self.assertEqual(body.get("teams"), 8)


class PredictMatchLeagueAliasTests(_Base):
    def test_predict_match_league_slug_filters_history(self):
        # On the pre-fix code the filter was ignored: 40 completed
        # matches and competition_filter null.
        status, body = self._get(
            "/api/predictions/match?home_id=team:borussia-dortmund"
            "&away_id=team:bayern-munich&league=ger.1")
        self.assertEqual(status, 200)
        item = body.get("item", {})
        self.assertEqual(item.get("fixture", {}).get("league_id"),
                         "league:bundesliga")
        self.assertEqual(item.get("evidence", {}).get("completed_matches"),
                         20)
        self.assertEqual(
            item.get("evidence", {}).get("competition_filter"),
            "league:bundesliga")


if __name__ == "__main__":
    unittest.main()
