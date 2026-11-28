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


if __name__ == "__main__":
    unittest.main()
