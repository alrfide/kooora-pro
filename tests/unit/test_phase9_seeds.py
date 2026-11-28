"""Phase 9 guardrails: deterministic seeds and credential-aware providers."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from database import seed as seed_module  # noqa: E402
from services.api.providers import registry  # noqa: E402


class SeedCatalogTests(unittest.TestCase):
    def test_default_catalog_is_deterministic_and_labelled(self):
        catalog = seed_module.load_catalog()
        ids = [item["id"] for item in catalog["entities"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(catalog["source"], "seed")
        for item in catalog["entities"]:
            with self.subTest(entity=item["id"]):
                self.assertTrue(item["id"].startswith("seed-"))
                self.assertIs(item["attributes"].get("seed"), True)
                self.assertEqual(item["attributes"].get("source"), "seed")
                self.assertTrue(item["display_name"])
        blob = json.dumps(catalog)
        for forbidden in ("home_score", "away_score", "status", "minute", "kickoff"):
            self.assertNotIn(f'"{forbidden}"', blob)

    def test_validation_rejects_duplicates_and_live_fields(self):
        catalog = seed_module.load_catalog()
        duplicate = copy.deepcopy(catalog)
        duplicate["entities"][1]["id"] = duplicate["entities"][0]["id"]
        with self.assertRaises(seed_module.SeedError):
            seed_module.validate_catalog(duplicate)

        live = copy.deepcopy(catalog)
        live["entities"][0]["attributes"]["status"] = "FT"
        with self.assertRaises(seed_module.SeedError):
            seed_module.validate_catalog(live)

        unknown = copy.deepcopy(catalog)
        unknown["entities"][0]["type"] = "score"
        with self.assertRaises(seed_module.SeedError):
            seed_module.validate_catalog(unknown)


class ProviderRegistryTests(unittest.TestCase):
    def test_selection_prefers_configured_provider(self):
        env = {"DATA_PROVIDER": "openligadb"}
        self.assertEqual(registry.selection("fixtures", env)[0], "openligadb")
        self.assertEqual(registry.selection("live_scores", {})[0], "espn")
        self.assertNotIn("thesportsdb", registry.selection("live_scores", {}))

    def test_missing_key_removes_provider_from_selection(self):
        env = {"DATA_PROVIDER": "api-football", "APIFOOTBALL_KEY": ""}
        selected = registry.selection("fixtures", env)
        self.assertNotIn("api-football", selected)
        self.assertNotEqual(registry.fallback("fixtures", env), "api-football")
        self.assertEqual(registry.selection("fixtures", dict(
            env, APIFOOTBALL_KEY="key"))[0], "api-football")

    def test_describe_is_secret_free(self):
        described = registry.describe({"APIFOOTBALL_KEY": "secret-value-123"})
        self.assertTrue(next(item for item in described
                             if item["name"] == "api-football")["configured"])
        self.assertNotIn("secret-value-123", json.dumps(described))

    def test_unknown_domain_falls_back_to_seed(self):
        self.assertEqual(registry.fallback("no_such_domain", {}), registry.SEED_SOURCE)
        self.assertEqual(registry.fallback("team_metadata", {}), "thesportsdb")


if __name__ == "__main__":
    unittest.main()
