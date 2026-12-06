"""CanonicalStore.ensure_entities must upsert a batch in ONE connection
(audit cycle 247).

Live symptom 2026-12-06: /api/hub/leagues?limit=100 answered in
59.77s / 61.76s for 21 rows -- the live smoke's 60s curl timeout
tripped on it ("hub leagues list non-empty -- total None"). Root cause:
GlobalDataHub._ensure_league_entities seeded the leagues by calling
ensure_entity per league, and each ensure_entity opens its own fresh
connection; on the Supabase pooler each fresh psycopg connection costs
~3s of TCP+TLS+SCRAM, so 21 leagues cost ~60s. The fix batches the
upserts in one connection (same validation, same type-conflict guard,
same upsert per row) and _ensure_league_entities calls it once.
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

from services.api.persistence import CanonicalStore, PersistenceError  # noqa: E402


class EnsureEntitiesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "canonical.db"
        self.store = CanonicalStore(self.db)
        self.leagues = [
            ("league", f"League {i:02d}", {"country": "Testland"},
             f"league:test-{i:02d}") for i in range(21)]

    def tearDown(self):
        self.tmp.cleanup()

    def test_batch_opens_one_connection(self):
        orig_connect = CanonicalStore._connect
        calls = []

        @contextmanager
        def counting_connect(self):
            calls.append(1)
            with orig_connect(self) as db:
                yield db

        with mock.patch.object(CanonicalStore, "_connect",
                               counting_connect):
            ids = self.store.ensure_entities(self.leagues)
        self.assertEqual(len(calls), 1)
        self.assertEqual(ids, [row[3] for row in self.leagues])
        stored = self.store.list_entities("league", 100)
        self.assertEqual(len(stored), 21)
        self.assertEqual(
            {row["display_name"] for row in stored},
            {row[1] for row in self.leagues})
        self.assertEqual(
            self.store.get_entity("league", "league:test-07")["display_name"],
            "League 07")

    def test_batch_is_idempotent(self):
        self.store.ensure_entities(self.leagues)
        self.store.ensure_entities(self.leagues)
        self.assertEqual(len(self.store.list_entities("league", 100)), 21)

    def test_type_conflict_rolls_the_batch_back(self):
        self.store.ensure_entity("team", "Some Team", {}, "shared-id")
        with self.assertRaises(PersistenceError):
            self.store.ensure_entities([
                ("league", "First League", {}, "league:first"),
                ("league", "Clashing League", {}, "shared-id"),
            ])
        # The whole batch rolled back: not even the first row landed.
        self.assertIsNone(self.store.get_entity("league", "league:first"))

    def test_ensure_entity_still_works_and_validates(self):
        entity_id = self.store.ensure_entity(
            "team", "Some Team", {"country": "X"}, "team:some")
        self.assertEqual(entity_id, "team:some")
        self.assertEqual(
            self.store.get_entity("team", "team:some")["display_name"],
            "Some Team")
        with self.assertRaises(PersistenceError):
            self.store.ensure_entity("team", "", {}, "team:empty")
        with self.assertRaises(PersistenceError):
            self.store.ensure_entity("team", "No Id", {}, "")


if __name__ == "__main__":
    unittest.main()
