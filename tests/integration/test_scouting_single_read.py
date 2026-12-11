"""Scouting profiles() must answer from ONE snapshot connection (audit cycle 247).

Live symptom 2026-12-06: /api/scouting/players?limit=5 answered in
12.4-14.4s cold, five consecutive cycles (12.89/12.57/12.40/12.48/14.43).
Root cause: profiles() opened three fresh connections -- scouting_catalogue
plus one source_records read each for lineup and event records in the
derived fallback -- and each fresh psycopg connection to the Supabase
pooler costs ~3s of TCP+TLS+SCRAM (the same disease cycle 245 fixed in
the hub and in /api/hub/players). The fix: CanonicalStore.scouting_snapshot
reads players + statistics + lineups + events in one connection, and
derived_player_profiles accepts the pre-read rows instead of re-reading.
Same rows, same order, same limits as the three separate reads.
"""
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.persistence import CanonicalStore  # noqa: E402
from services.api.scouting import ScoutingEngine  # noqa: E402


class ScoutingSingleReadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "canonical.db"
        store = CanonicalStore(self.db)
        # Live shape (audit cycle 30): canonical players exist but no
        # statistic links to them, so profiles() takes the derived
        # fallback -- the path that used to open the extra connections.
        store.ensure_entity(
            "player", "Abdallah Sima",
            {"position": "F", "current_team": "Lens"},
            entity_id="player:thesportsdb:34123456")
        store.ensure_entity(
            "player", "Afonso Moreira",
            {"position": "Attacker",
             "current_team": "Bayer 04 Leverkusen"},
            entity_id="player:thesportsdb:34222507")
        store.record_source("espn", "statistics", "espn-1:lens:stats", {
            "fixture_id": "espn-1", "team": "Lens",
            "statistics": [{"name": "possession", "value": 55}]})
        store.record_source("espn", "lineup", "espn-1:lens", {
            "fixture_id": "espn-1", "team": "Lens",
            "players": [{"name": "Abdallah Sima", "position": "F",
                         "starter": True}]})
        store.record_source("espn", "event", "e1", {
            "id": "e1", "fixture_id": "espn-1", "type": "goal",
            "player": "Abdallah Sima", "team": "Lens", "assist": None})
        self.store = store
        self.engine = ScoutingEngine(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_profiles_opens_one_connection(self):
        # The old path opened 3 fresh connections (catalogue + lineup
        # + event); the snapshot needs exactly 1. Egress guard
        # 2026-12-11 adds one tiny catalogue-fingerprint aggregate
        # before it (dozens of bytes) so repeat calls within 300 s
        # skip the snapshot transfer entirely: cold = fingerprint +
        # snapshot (2), warm = fingerprint only (1). The engine is
        # built before the patch, so its init opens are not counted.
        orig_connect = CanonicalStore._connect
        calls = []

        @contextmanager
        def counting_connect(self):
            calls.append(1)
            with orig_connect(self) as db:
                yield db

        with mock.patch.object(CanonicalStore, "_connect",
                               counting_connect):
            profiles = self.engine.profiles()
            self.assertEqual(len(calls), 2)
            calls.clear()
            self.engine.profiles()
            self.assertEqual(len(calls), 1)
        by_name = {p["player"]: p for p in profiles}
        self.assertEqual(by_name["Abdallah Sima"]["identity"],
                         "derived-from-stored-lineups")
        self.assertEqual(by_name["Abdallah Sima"]["appearances"], 1)
        self.assertEqual(by_name["Abdallah Sima"]["goals"], 1)
        self.assertGreater(by_name["Abdallah Sima"]["sample_records"], 0)

    def test_snapshot_matches_the_separate_reads(self):
        players, statistics, lineups, events = \
            self.store.scouting_snapshot()
        cat_players, cat_records = self.store.scouting_catalogue()
        self.assertEqual(players, cat_players)
        self.assertEqual(statistics, cat_records)
        by_id = lambda rows: sorted(rows, key=lambda r: r["external_id"])
        self.assertEqual(by_id(lineups),
                         by_id(self.store.source_records("espn", "lineup")))
        self.assertEqual(by_id(events),
                         by_id(self.store.source_records("espn", "event")))

    def test_canonical_path_still_used_when_a_statistic_links(self):
        # One linked statistic keeps the canonical path (cycle-30
        # contract); the snapshot must not force the derived fallback.
        self.store.record_source("espn", "statistics", "espn-1:linked", {
            "fixture_id": "espn-1",
            "players": [{"canonical_player_id":
                         "player:thesportsdb:34123456",
                         "appearances": 3, "goals": 2, "minutes": 270,
                         "season": "2026-27",
                         "competition": "Ligue 1"}]})
        profiles = ScoutingEngine(self.db).profiles()
        by_name = {p["player"]: p for p in profiles}
        sima = by_name["Abdallah Sima"]
        self.assertNotEqual(sima.get("identity"),
                            "derived-from-stored-lineups")
        self.assertEqual(sima["sample_records"], 1)
        self.assertEqual(sima["appearances"], 3)
        self.assertEqual(sima["goals"], 2)


if __name__ == "__main__":
    unittest.main()
