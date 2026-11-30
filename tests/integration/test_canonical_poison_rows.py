"""Regression: one unreadable canonical row must never take down a board.

Audit cycle 21 (2026-11-30): /api/stats/top-assists, /api/players/profile,
/api/ratings/season, /api/ratings/team-of-the-week, /api/ratings/match,
/api/analytics/match and /api/matches/<id>/center all answered 502 with an
empty body while /api/stats/top-scorers, Elo, rankings, the SEO deep-link
pages and the sitemaps stayed 200. Every broken path scans the canonical
source records (espn event/lineup payloads); every working path reads the
primary tables or the lineup-only player index. A local rebuild of the
whole stored ESPN window (123 finished matches, 2,017 events) plus the
older sitemap matches passes, so the live store holds at least one row
whose payload does not survive the scan -- a truncated JSON blob, a JSON
value that is not an object, or a lineup whose ``players`` is not a list
of objects. The readers below must skip such rows instead of raising.
"""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))

from services.api import player_data
from services.api import ratings as ratings_module
from services.api import seo_pages
from services.api.derived_players import derived_player_profiles
from services.api.persistence import CanonicalStore

MATCH = {'id': 'm1', 'home': 'X', 'away': 'Y', 'home_score': 2,
         'away_score': 1, 'status': 'FT', 'kickoff': '2026-11-27T12:15:00Z',
         'league': 'Test League'}


def _good_lineup():
    return {"fixture_id": "m1", "team": "X",
            "players": [{"name": "Good", "position": "ST",
                         "starter": True, "subbed_in": False}]}


def _good_event():
    return {"id": "e1", "fixture_id": "m1", "type": "goal",
            "player": "Good", "team": "X", "assist": "Helper"}


class PoisonRowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "canonical.db"
        self.store = CanonicalStore(self.db)
        self.store.record_source("espn", "lineup", "m1:X", _good_lineup())
        self.store.record_source("espn", "event", "e1", _good_event())
        self.matches_by_id = {"m1": MATCH}

    def tearDown(self):
        self.tmp.cleanup()

    def _insert_raw(self, source, entity_type, external_id, payload_json):
        db = sqlite3.connect(self.db)
        db.execute(
            "INSERT INTO source_record(id,source,entity_type,external_id,"
            "canonical_entity_id,payload_json,payload_hash,first_seen_at,"
            "last_seen_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (f"{source}:{entity_type}:{external_id}", source, entity_type,
             external_id, None, payload_json, "x" * 64, 1, 1))
        db.commit()
        db.close()

    def test_source_records_skips_unparseable_json(self):
        self._insert_raw("espn", "event", "bad-json", '{"broken": ')
        rows = self.store.source_records("espn", "event")
        self.assertEqual([r["external_id"] for r in rows], ["e1"])

    def test_source_records_skips_non_object_json(self):
        self._insert_raw("espn", "event", "list-payload", "[1, 2, 3]")
        self._insert_raw("espn", "event", "string-payload", '"just a string"')
        rows = self.store.source_records("espn", "event")
        self.assertEqual([r["external_id"] for r in rows], ["e1"])

    def test_list_match_details_skips_poison_rows(self):
        self._insert_raw("espn", "event", "bad-json", '{"broken": ')
        self._insert_raw("espn", "lineup", "list-payload", "[1]")
        items = self.store.list_match_details("m1", 100)
        self.assertEqual(len(items), 2)
        self.assertTrue(all(i["external_id"] in ("e1", "m1:X")
                            for i in items))

    def test_ratings_survive_players_as_dict(self):
        self.store.record_source("espn", "lineup", "m9:Z", {
            "fixture_id": "m9", "team": "Z",
            "players": {"a": {"name": "DictPlayer", "starter": True}}})
        rows = ratings_module.match_ratings(
            self.store, self.matches_by_id, "m1")
        self.assertEqual([r["player"] for r in rows], ["Good"])
        season = ratings_module.season_ratings(
            self.store, self.matches_by_id, 20, 1)
        self.assertEqual([r["player"] for r in season], ["Good"])
        totw = ratings_module.team_of_the_week(
            self.store, self.matches_by_id)
        self.assertEqual([p["player"] for p in totw["players"]], ["Good"])

    def test_ratings_survive_string_player_entry(self):
        self.store.record_source("espn", "lineup", "m1:X", {
            "fixture_id": "m1", "team": "X",
            "players": ["NotADict",
                        {"name": "Good", "position": "ST", "starter": True}]})
        rows = ratings_module.match_ratings(
            self.store, self.matches_by_id, "m1")
        self.assertEqual([r["player"] for r in rows], ["Good"])

    def test_player_profile_survives_poison_lineup(self):
        self.store.record_source("espn", "lineup", "m9:Z", {
            "fixture_id": "m9", "team": "Z", "players": "not-a-list"})
        profile = player_data.build_player_profile(
            self.store, self.matches_by_id, "Good", None)
        self.assertIsNotNone(profile)
        self.assertEqual(profile["totals"]["goals"], 1)

    def test_player_index_survives_poison_lineup(self):
        self.store.record_source("espn", "lineup", "m9:Z", {
            "fixture_id": "m9", "team": "Z",
            "players": [{"name": "DictPlayer", "starter": True}, "junk"]})
        index = seo_pages.build_player_index(self.store, self.matches_by_id)
        names = {slot["name"] for slot in index.values()}
        self.assertIn("Good", names)
        self.assertIn("DictPlayer", names)

    def test_derived_profiles_survive_poison_lineup(self):
        self.store.record_source("espn", "lineup", "m9:Z", {
            "fixture_id": "m9", "team": "Z", "players": "not-a-list"})
        profiles = {p["player"] for p in
                    derived_player_profiles(self.store)}
        self.assertIn("Good", profiles)

    def test_search_entities_keeps_entity_with_empty_attributes(self):
        # The entity identity (id/display_name) is intact; only the
        # attributes blob is unreadable, so search still finds the club
        # and degrades its attributes to {} instead of raising.
        self.store.ensure_entity("team", "BrokenAttrs", {}, "team:broken")
        db = sqlite3.connect(self.db)
        db.execute("UPDATE canonical_entity SET attributes_json='{\"x\": ' "
                   "WHERE id='team:broken'")
        db.commit()
        db.close()
        items, total = self.store.search_entities("team", "Broken")
        self.assertEqual(total, 1)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["attributes"], {})


if __name__ == "__main__":
    unittest.main()
