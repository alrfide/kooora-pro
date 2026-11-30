"""Phase 5 integration: scouting derivation from stored canonical records."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))


from services.api.derived_players import derived_player_profiles
from services.api.persistence import CanonicalStore
from services.api.scouting import ScoutingEngine


class DerivedScoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "canonical.db"
        store = CanonicalStore(self.db)
        store.record_source("espn", "lineup", "m1:X", {
            "fixture_id": "m1", "team": "X",
            "players": [
                {"name": "Keeper", "position": "G", "starter": True},
                {"name": "Back", "position": "CD-L", "starter": True},
                {"name": "Bench", "position": "ST", "starter": False,
                 "subbed_in": False},
                {"name": "Sub", "position": "CM", "starter": False,
                 "subbed_in": True},
            ]})
        store.record_source("espn", "event", "e1", {
            "id": "e1", "fixture_id": "m1", "type": "goal",
            "player": "Sub", "team": "X", "assist": "Back"})
        self.store = store

    def tearDown(self):
        self.tmp.cleanup()

    def test_profiles_derive_appearances_goals_and_groups(self):
        profiles = {p["player"]: p
                    for p in derived_player_profiles(self.store)}
        self.assertEqual(profiles["Keeper"]["appearances"], 1)
        self.assertEqual(profiles["Keeper"]["position_group"], "goalkeeper")
        self.assertEqual(profiles["Back"]["position_group"], "defender")
        self.assertEqual(profiles["Back"]["assists"], 1)
        self.assertEqual(profiles["Sub"]["goals"], 1)
        self.assertEqual(profiles["Sub"]["position_group"], "midfielder")
        # A squad player who never entered is not an appearance.
        self.assertEqual(profiles["Bench"]["appearances"], 0)

    def test_per_90_is_honestly_unavailable(self):
        for profile in derived_player_profiles(self.store):
            self.assertIsNone(profile["minutes"])
            self.assertIsNone(profile["contributions_per_90"])

    def test_scouting_engine_falls_back_to_derivation(self):
        profiles = ScoutingEngine(self.db).profiles()
        self.assertEqual(len(profiles), 4)
        self.assertTrue(all(p["identity"] == "derived-from-stored-lineups"
                            for p in profiles))


class CanonicalScoutingFallbackTests(unittest.TestCase):
    """Audit cycle 30: canonical players exist but no statistic links
    to them, so the canonical path yields 0 apps / 0 goals for every
    player. The only statistics writer (player_data.persist_summary)
    stores TEAM-level statistics with no player_id, so this is the
    live shape, not an empty store — the derived fallback must trigger
    here too, not only when the canonical catalogue is empty."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "canonical.db"
        store = CanonicalStore(self.db)
        store.ensure_entity(
            "player", "Abdallah Sima",
            {"position": "F", "current_team": "Lens"},
            entity_id="player:thesportsdb:34123456")
        store.ensure_entity(
            "player", "Afonso Moreira",
            {"position": "Attacker",
             "current_team": "Bayer 04 Leverkusen"},
            entity_id="player:thesportsdb:34222507")
        # Team-level statistics exactly as persist_summary writes them:
        # no "players" list, no player_id / canonical_player_id.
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

    def tearDown(self):
        self.tmp.cleanup()

    def test_falls_back_to_derivation_when_no_linked_statistics(self):
        profiles = ScoutingEngine(self.db).profiles()
        by_name = {p["player"]: p for p in profiles}
        self.assertEqual(by_name["Abdallah Sima"]["identity"],
                         "derived-from-stored-lineups")
        self.assertEqual(by_name["Abdallah Sima"]["appearances"], 1)
        self.assertEqual(by_name["Abdallah Sima"]["goals"], 1)
        self.assertGreater(by_name["Abdallah Sima"]["sample_records"], 0)

    def test_keeps_canonical_when_a_statistic_links(self):
        # One linked statistic record keeps the canonical path: the
        # fallback must not fire when the designed pipeline has data.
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
        # The unlinked canonical player stays a zero canonical profile.
        self.assertEqual(by_name["Afonso Moreira"]["sample_records"], 0)


if __name__ == "__main__":
    unittest.main()
