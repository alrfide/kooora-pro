"""Record-carried goal events are persisted into the events table
(audit cycle 120).

Live symptom 2026-12-03: /api/stats/rankings?type=player&league=ger.1
(and season=all) reads 0 players while eng.1/esp.1/ita.1/fra.1 all
read 17-40 — and a stored Bundesliga centre (openligadb-83246) shows
an empty timeline. Root cause, proved live and in code:

* OpenLigaDB records DO carry goal events (parse_matches builds them
  from the goals array, scorer + minute) and football-json records do
  too (_parse_goals), and merge_match unions them into the canonical
  payload — but save_match only stored the match row, never the
  events table. The centre timeline, top scorers/assists and the
  player rankings all read the events table, which was fed solely by
  ESPN summary ingestion (player_data.persist_summary).
* Bundesliga's stored finished matches are OpenLigaDB-sourced, so
  their scorers were invisible everywhere; the live ESPN window
  currently holds no finished Bundesliga match to heal it from.

The fix (services/api/server.py save_match + the two parsers):
save_match persists the record's events into the events table with
stable ids (provider goal id when present, else a content-derived
id), refreshed per event source so ESPN summary rows and manual rows
are never touched; the parsers emit the canonical lowercase event
vocabulary ('goal' / 'penalty_goal' / 'own_goal', as ESPN's
parse_summary does) so an own goal is never credited as a scored
goal — the live OpenLigaDB payload proves the trap is real
(Vagnoman 52' for Stuttgart, then 57' own goal credited to Bayern).

TDD: the persistence tests fail on the old code (0 rows in the
events table) and the typing tests fail ('GOAL' for an own goal).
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
from services.api.providers import openligadb, football_json  # noqa: E402
from services.api.sync.multi_provider import upsert_records  # noqa: E402
import server  # noqa: E402


def _openligadb_payload():
    """Mirrors the real live getmatchdata/bl1 payload (match 83156)."""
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


def _football_json_payload():
    return {"matches": [{
        "team1": "Bayern Munich", "team2": "RB Leipzig",
        "date": "2026-08-22", "time": "18:30", "round": "Matchday 1",
        "score": {"ft": [4, 1]},
        "goals1": [{"name": "H. Kane", "minute": 10},
                   {"name": "L. Goretzka", "minute": 40, "penalty": True}],
        "goals2": [{"name": "Xavi Simons", "minute": 30},
                   {"name": "W. Orban", "minute": 64, "owngoal": True}],
    }]}


def _events_of(store, match_id):
    with store.connect() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,match_id,minute,type,detail,team,player,source "
            "FROM events WHERE match_id=? ORDER BY minute,player",
            (match_id,))]


class OpenLigaDbEventTypingTests(unittest.TestCase):
    def test_regular_penalty_and_own_goal_typed_canonically(self):
        records = openligadb.parse_matches(_openligadb_payload(), "bl1")
        self.assertEqual(len(records), 1)
        events = records[0]["events"]
        self.assertEqual(len(events), 5)
        by_player_minute = {(e["player"], e["minute"]): e for e in events}
        self.assertEqual(
            by_player_minute[("D. Upamecano", 21)]["type"], "goal")
        self.assertEqual(
            by_player_minute[("H. Kane", 78)]["type"], "penalty_goal")
        self.assertEqual(
            by_player_minute[("H. Kane", 78)]["detail"], "Penalty goal")
        own = by_player_minute[("J. Vagnoman", 57)]
        # The trap: an own goal must never read as a scored goal.
        self.assertEqual(own["type"], "own_goal")
        self.assertEqual(own["detail"], "Own goal")
        self.assertEqual(own["team"], "Bayern Munich")

    def test_goal_ids_are_stable_provider_ids(self):
        records = openligadb.parse_matches(_openligadb_payload(), "bl1")
        self.assertEqual(records[0]["events"][0]["id"],
                         "openligadb-goal-146249")

    def test_unfinished_match_carries_no_events(self):
        payload = _openligadb_payload()
        payload[0]["matchIsFinished"] = False
        records = openligadb.parse_matches(payload, "bl1")
        self.assertEqual(records[0]["events"], [])


class FootballJsonEventTypingTests(unittest.TestCase):
    def test_own_goal_and_penalty_typed_canonically(self):
        records = football_json.parse_matches(
            _football_json_payload(), "2026-27", "de.1")
        self.assertEqual(len(records), 1)
        events = records[0]["events"]
        self.assertEqual(len(events), 4)
        by_player = {e["player"]: e for e in events}
        self.assertEqual(by_player["H. Kane"]["type"], "goal")
        self.assertEqual(by_player["L. Goretzka"]["type"], "penalty_goal")
        self.assertEqual(by_player["W. Orban"]["type"], "own_goal")
        self.assertEqual(by_player["W. Orban"]["detail"], "Own goal")


class SaveMatchPersistsEventsTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.path = str(Path(self._folder.name) / "record-events.db")
        self.store = primary_db.PrimaryStore(self.path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())

    def tearDown(self):
        self._folder.cleanup()

    def test_openligadb_goals_land_in_events_table(self):
        record = openligadb.parse_matches(_openligadb_payload(), "bl1")[0]
        with self.store.connect() as c:
            server.save_match(c, record, "openligadb")
        rows = _events_of(self.store, "openligadb-83156")
        self.assertEqual(len(rows), 5)
        self.assertEqual(
            {r["type"] for r in rows}, {"goal", "penalty_goal", "own_goal"})
        self.assertTrue(all(r["source"] == "openligadb" for r in rows))
        self.assertIn("openligadb-goal-146249", {r["id"] for r in rows})

    def test_resave_is_idempotent(self):
        record = openligadb.parse_matches(_openligadb_payload(), "bl1")[0]
        with self.store.connect() as c:
            server.save_match(c, record, "openligadb")
            server.save_match(c, record, "openligadb")
        rows = _events_of(self.store, "openligadb-83156")
        self.assertEqual(len(rows), 5)
        self.assertEqual(len({r["id"] for r in rows}), 5)

    def test_football_json_goals_land_with_derived_ids(self):
        record = football_json.parse_matches(
            _football_json_payload(), "2026-27", "de.1")[0]
        with self.store.connect() as c:
            server.save_match(c, record, "football-json")
            server.save_match(c, record, "football-json")
        rows = _events_of(self.store, record["id"])
        self.assertEqual(len(rows), 4)
        self.assertEqual(len({r["id"] for r in rows}), 4)
        self.assertTrue(all(r["source"] == "football-json" for r in rows))
        self.assertEqual(
            {r["type"] for r in rows}, {"goal", "penalty_goal", "own_goal"})

    def test_espn_summary_rows_are_never_touched(self):
        record = openligadb.parse_matches(_openligadb_payload(), "bl1")[0]
        with self.store.connect() as c:
            server.save_match(c, record, "openligadb")
            c.execute(
                "INSERT INTO events(id,match_id,minute,type,detail,team,"
                "player,source) VALUES(?,?,?,?,?,?,?,?)",
                ("espn-ev-1", "openligadb-83156", 21, "goal", "Goal",
                 "Bayern Munich", "D. Upamecano", "espn"))
        with self.store.connect() as c:
            server.save_match(c, record, "openligadb")
        rows = _events_of(self.store, "openligadb-83156")
        self.assertEqual(len(rows), 6)
        self.assertIn("espn-ev-1", {r["id"] for r in rows})

    def test_espn_record_with_no_events_writes_nothing(self):
        match = {"id": "espn-1", "league": "Bundesliga",
                 "country": "Germany", "home": "Bayern Munich",
                 "away": "VfB Stuttgart", "home_score": 3, "away_score": 1,
                 "status": "FT", "minute": 90,
                 "kickoff": "2026-08-28T18:30:00Z", "source": "espn",
                 "demo": False, "events": []}
        with self.store.connect() as c:
            server.save_match(c, match, "espn")
        self.assertEqual(_events_of(self.store, "espn-1"), [])

    def test_merge_into_espn_record_persists_goals_under_espn_id(self):
        espn = {"id": "espn-401888888", "home": "Bayern Munich",
                "away": "VfB Stuttgart", "home_score": 3, "away_score": 1,
                "status": "FT", "minute": 90,
                "kickoff": "2026-08-28T18:30:00Z", "league": "Bundesliga",
                "country": "Germany", "source": "espn", "demo": False,
                "events": []}
        with self.store.connect() as c:
            server.save_match(c, espn, "espn")
        records = openligadb.parse_matches(_openligadb_payload(), "bl1")
        report = upsert_records(self.store.connect, server.save_match,
                                records, "openligadb")
        self.assertEqual(report["merged"], 1)
        rows = _events_of(self.store, "espn-401888888")
        self.assertEqual(len(rows), 5)
        with self.store.connect() as c:
            payload = json.loads(c.execute(
                "SELECT payload FROM matches WHERE id='espn-401888888'"
            ).fetchone()["payload"])
        self.assertEqual(len(payload["events"]), 5)


class RankingsSeeRecordEventsTests(unittest.TestCase):
    """End to end over live HTTP: the ger.1 player ranking counts
    OpenLigaDB scorers once their events are persisted."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "record-events-http.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            record = openligadb.parse_matches(
                _openligadb_payload(), "bl1")[0]
            server.save_match(connection, record, "openligadb")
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

    def test_bundesliga_player_ranking_counts_openligadb_scorers(self):
        status, body = self._get(
            "/api/stats/rankings?type=player&league=ger.1&season=all")
        self.assertEqual(status, 200)
        scorers = {item["player"]: item["goals"]
                   for item in body["items"]}
        # The own goal must not credit Vagnoman with a second goal.
        self.assertEqual(scorers.get("D. Upamecano"), 1)
        self.assertEqual(scorers.get("M. Olise"), 1)
        self.assertEqual(scorers.get("H. Kane"), 1)
        self.assertEqual(scorers.get("J. Vagnoman"), 1)

    def test_top_scorers_board_counts_them_too(self):
        status, body = self._get("/api/stats/top-scorers?season=all")
        self.assertEqual(status, 200)
        scorers = {item["player"]: item["goals"]
                   for item in body["items"]}
        self.assertEqual(scorers.get("D. Upamecano"), 1)
        self.assertEqual(scorers.get("J. Vagnoman"), 1)


if __name__ == "__main__":
    unittest.main()
