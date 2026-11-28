"""HTTP-free integration: the seed CLI writes an idempotent canonical catalog."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from database import seed as seed_module  # noqa: E402
from services.api.persistence.store import CanonicalStore  # noqa: E402


class SeedRunnerTests(unittest.TestCase):
    def test_cli_verify_and_apply(self):
        verify = subprocess.run(
            [sys.executable, "database/seed.py", "--verify"], cwd=ROOT,
            text=True, capture_output=True, check=False)
        self.assertEqual(verify.returncode, 0, verify.stderr)
        self.assertEqual(json.loads(verify.stdout)["status"], "verified")

        with tempfile.TemporaryDirectory() as folder:
            database = str(Path(folder) / "canonical.db")
            apply = subprocess.run(
                [sys.executable, "database/seed.py", "--database", database],
                cwd=ROOT, text=True, capture_output=True, check=False)
            self.assertEqual(apply.returncode, 0, apply.stderr)
            report = json.loads(apply.stdout)
            self.assertEqual(report["status"], "seeded")
            self.assertEqual(report["upserted"]["league"], 4)
            self.assertEqual(report["upserted"]["team"], 8)
            self.assertTrue(Path(database).is_file())

    def test_reapplying_catalog_does_not_duplicate_entities(self):
        catalog = seed_module.load_catalog()
        with tempfile.TemporaryDirectory() as folder:
            store = CanonicalStore(backend="sqlite",
                                   path=str(Path(folder) / "canonical.db"))
            first = seed_module.apply_catalog(catalog, store)
            second = seed_module.apply_catalog(catalog, store)
            self.assertEqual(first["upserted"], second["upserted"])
            counts = store.counts()
            self.assertEqual(counts["canonical_entity"], len(catalog["entities"]))
            self.assertEqual(counts["source_record"], len(catalog["entities"]))
            self.assertEqual(counts["entity_link"], len(catalog["entities"]))

    def test_seeded_teams_are_queryable_with_provenance(self):
        catalog = seed_module.load_catalog()
        with tempfile.TemporaryDirectory() as folder:
            store = CanonicalStore(backend="sqlite",
                                   path=str(Path(folder) / "canonical.db"))
            seed_module.apply_catalog(catalog, store)
            teams = store.source_records("seed", "team")
            external_ids = {item["external_id"] for item in teams}
            self.assertIn("arsenal", external_ids)
            self.assertIn("bayern-munich", external_ids)
            self.assertTrue(all(item["payload"]["seed"] is True for item in teams))


if __name__ == "__main__":
    unittest.main()
