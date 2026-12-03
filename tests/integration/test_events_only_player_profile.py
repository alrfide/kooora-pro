"""Profiles and search for players known only from stored goal events
(audit cycle 120, follow-on to the record-events fix).

Live symptom 2026-12-03, surfaced by the record-events fix itself:
the leaderboards now name OpenLigaDB / football-json scorers (their
goal events are persisted into the events table), but
/api/players/profile and /api/search?type=player only read ESPN
source records — so the new top scorer (N. Fullkrug, 11 goals) has
no profile (404 "no persisted player data") and search cannot find
him at all, although the stats page renders his name as a
player-link button. The same gap breaks the catalog round-trip
(search -> /api/catalog/players/<id>).

The fix: build_player_profile and derived_player_profiles accept
``extra_events`` rows from the primary events table, merged with the
ESPN source-record events and de-duplicated by
(match, minute, type, player) so a goal present in both places is
never counted twice. The three server call sites (profile endpoint,
search player fallback, catalog list + item) pass the stored rows.

TDD: the profile/search/catalog tests fail on the old code (404 /
empty results) and pass on the new code; the dedupe tests fail if
the merge double-counts.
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
from services.api import player_data  # noqa: E402
from services.api.derived_players import (  # noqa: E402
    derived_player_id, derived_player_profiles)
from services.api.persistence import CanonicalStore  # noqa: E402
from services.api.providers import openligadb  # noqa: E402
import server  # noqa: E402


def _openligadb_payload():
    """Same live-shaped payload as test_record_events_persist."""
    return [{
        "matchID": 83156, "matchDateTimeUTC": "2026-08-28T18:30:00Z",
        "matchIsFinished": True,
        "team1": {"teamName": "Bayern Munich", "teamIconUrl": ""},
        "team2": {"teamName": "VfB Stuttgart", "teamIconUrl": ""},
        "matchResults": [{"resultTypeID": 2, "pointsTeam1": 4,
                          "pointsTeam2": 1}],
        "goals": [
            {"goalID": 146249, "scoreTeam1": 1, "scoreTeam2": 0,
             "matchMinute": 21, "goalGetterName": "D. Upamecano",
             "isPenalty": False, "isOwnGoal": False},
            {"goalID": 146252, "scoreTeam1": 1, "scoreTeam2": 1,
             "matchMinute": 52, "goalGetterName": "J. Vagnoman",
             "isPenalty": False, "isOwnGoal": False},
            {"goalID": 146253, "scoreTeam1": 2, "scoreTeam2": 1,
             "matchMinute": 55, "goalGetterName": "M. Olise",
             "isPenalty": False, "isOwnGoal": False},
            {"goalID": 146254, "scoreTeam1": 3, "scoreTeam2": 1,
             "matchMinute": 57, "goalGetterName": "J. Vagnoman",
             "isPenalty": False, "isOwnGoal": True},
            {"goalID": 146255, "scoreTeam1": 4, "scoreTeam2": 1,
             "matchMinute": 78, "goalGetterName": "H. Kane",
             "isPenalty": True, "isOwnGoal": False},
        ],
    }]


def _espn_event(event_id, player, team="Bayern Munich", kind="goal",
                minute=21):
    return {"id": event_id, "fixture_id": "openligadb-83156",
            "type": kind, "player": player, "team": team,
            "minute": minute, "detail": "Goal"}


def _extra_event(player, team, kind="goal", minute=21, match_id="m1"):
    return {"id": f"extra-{player}-{minute}", "match_id": match_id,
            "minute": minute, "type": kind, "detail": "Goal",
            "team": team, "player": player, "source": "openligadb"}


def _match_record(match_id="m1"):
    return {"id": match_id, "home": "Bayern Munich",
            "away": "VfB Stuttgart", "home_score": 4, "away_score": 1,
            "status": "FT", "minute": 90,
            "kickoff": "2026-08-28T18:30:00Z", "league": "Bundesliga",
            "country": "Germany", "source": "openligadb", "demo": False,
            "events": []}


class BuildPlayerProfileExtraEventsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CanonicalStore(Path(self.tmp.name) / "canonical.db")
        self.matches = {"m1": _match_record()}

    def tearDown(self):
        self.tmp.cleanup()

    def test_events_only_player_gets_a_profile(self):
        profile = player_data.build_player_profile(
            self.store, self.matches, "N. Fullkrug",
            extra_events=[_extra_event("N. Fullkrug", "SV Werder Bremen",
                                       minute=10, match_id="m1"),
                          _extra_event("N. Fullkrug", "SV Werder Bremen",
                                       minute=55, match_id="m1"),
                          _extra_event("N. Fullkrug", "SV Werder Bremen",
                                       kind="assist", minute=70,
                                       match_id="m1")])
        self.assertIsNotNone(profile)
        self.assertEqual(profile["totals"]["goals"], 2)
        self.assertEqual(profile["totals"]["assists"], 0)
        # An assist is recorded on the goal event itself; an event of
        # type 'assist' is not a goal event and must not inflate goals.
        self.assertEqual(len(profile["history"]), 1)
        self.assertEqual(profile["team"], "SV Werder Bremen")

    def test_own_goal_counts_as_own_goal_not_a_goal(self):
        profile = player_data.build_player_profile(
            self.store, self.matches, "J. Vagnoman",
            extra_events=[_extra_event("J. Vagnoman", "VfB Stuttgart",
                                       minute=52),
                          _extra_event("J. Vagnoman", "Bayern Munich",
                                       kind="own_goal", minute=57)])
        self.assertIsNotNone(profile)
        self.assertEqual(profile["totals"]["goals"], 1)
        self.assertEqual(profile["totals"]["own_goals"], 1)

    def test_same_goal_in_espn_records_and_extra_events_counts_once(self):
        self.store.record_source("espn", "event", "e1",
                                 _espn_event("e1", "D. Upamecano"))
        profile = player_data.build_player_profile(
            self.store, self.matches, "D. Upamecano",
            extra_events=[_extra_event("D. Upamecano", "Bayern Munich",
                                       minute=21, match_id="openligadb-83156")])
        self.assertIsNotNone(profile)
        self.assertEqual(profile["totals"]["goals"], 1)
        self.assertEqual(len(profile["history"][0]["events"]), 1)

    def test_no_records_and_no_extra_events_is_still_none(self):
        self.assertIsNone(player_data.build_player_profile(
            self.store, self.matches, "Nobody Unknown"))


class DerivedPlayerProfilesExtraEventsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CanonicalStore(Path(self.tmp.name) / "canonical.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_events_only_player_is_derived(self):
        profiles = derived_player_profiles(
            self.store,
            extra_events=[_extra_event("N. Fullkrug", "SV Werder Bremen",
                                       minute=10),
                          _extra_event("N. Fullkrug", "SV Werder Bremen",
                                       minute=55)])
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0]["player"], "N. Fullkrug")
        self.assertEqual(profiles[0]["goals"], 2)
        self.assertEqual(profiles[0]["player_id"],
                         derived_player_id("N. Fullkrug",
                                           "SV Werder Bremen"))

    def test_same_goal_in_espn_records_and_extra_events_counts_once(self):
        self.store.record_source("espn", "event", "e1",
                                 _espn_event("e1", "D. Upamecano"))
        profiles = derived_player_profiles(
            self.store,
            extra_events=[_extra_event("D. Upamecano", "Bayern Munich",
                                       minute=21,
                                       match_id="openligadb-83156")])
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0]["goals"], 1)

    def test_no_records_and_no_extra_events_is_empty(self):
        self.assertEqual(derived_player_profiles(self.store), [])


class EventsOnlyPlayerHttpTests(unittest.TestCase):
    """End to end over live HTTP on an isolated store seeded only with
    an OpenLigaDB record (fix 1 persists its events); the canonical
    store holds no player entities at all."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "events-only-http.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            record = openligadb.parse_matches(_openligadb_payload(), "bl1")[0]
            server.save_match(connection, record, "openligadb")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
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

    def test_profile_serves_events_only_scorer(self):
        status, body = self._get(
            "/api/players/profile?player=D.%20Upamecano")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["totals"]["goals"], 1)
        self.assertEqual(body["team"], "Bayern Munich")

    def test_profile_counts_own_goal_honestly(self):
        status, body = self._get(
            "/api/players/profile?player=J.%20Vagnoman")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["totals"]["goals"], 1)
        self.assertEqual(body["totals"]["own_goals"], 1)

    def test_search_finds_events_only_scorer(self):
        status, body = self._get("/api/search?q=Vagnoman&type=player")
        self.assertEqual(status, 200)
        names = [i.get("name") for i in body.get("items", [])]
        self.assertIn("J. Vagnoman", names)

    def test_search_catalog_round_trip_for_events_only_scorer(self):
        _, body = self._get("/api/search?q=Upamecano&type=player")
        items = [i for i in body.get("items", [])
                 if i.get("name") == "D. Upamecano"]
        self.assertTrue(items, body)
        pid = items[0]["id"]
        status, cat = self._get(
            "/api/catalog/players/" + urllib.request.quote(pid, safe=":@"))
        self.assertEqual(status, 200, cat)
        self.assertEqual((cat.get("item") or {}).get("name"),
                         "D. Upamecano")


if __name__ == "__main__":
    unittest.main()
