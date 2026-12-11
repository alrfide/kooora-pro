"""Delta cooperation helpers (docs/DATABASE_COOPERATION.md).

Pure-logic tests only: no live database is touched, per the
egress diet while Neon is frozen and Supabase is over quota.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.api.sync.db_cooperation import (  # noqa: E402
    MAX_BATCH_BYTES, decode_batch, encode_batch, plan_delta)


class PlanDeltaTests(unittest.TestCase):
    def test_only_changed_rows_oldest_first(self):
        rows = [{"id": "a", "_watermark": 10},
                {"id": "b", "_watermark": 30},
                {"id": "c", "_watermark": 20}]
        batch, watermark = plan_delta(rows, 15)
        self.assertEqual([r["id"] for r in batch], ["c", "b"])
        self.assertEqual(watermark, 30)

    def test_watermark_never_moves_backwards(self):
        batch, watermark = plan_delta([{"id": "a", "_watermark": 5}], 99)
        self.assertEqual(batch, [])
        self.assertEqual(watermark, 99)


class BatchCodecTests(unittest.TestCase):
    def test_round_trip_with_checksum(self):
        rows = [{"id": "team:arsenal", "display_name": "Arsenal",
                 "_watermark": 42}]
        blob, digest = encode_batch("canonical_entity", rows, 0, 42)
        header, decoded = decode_batch(blob, digest)
        self.assertEqual(header["table"], "canonical_entity")
        self.assertEqual(decoded, rows)

    def test_checksum_mismatch_refused(self):
        blob, _ = encode_batch("source_record", [], 0, 0)
        with self.assertRaises(ValueError):
            decode_batch(blob, "0" * 64)

    def test_unknown_table_refused(self):
        with self.assertRaises(ValueError):
            encode_batch("users", [], 0, 0)

    def test_oversized_batch_refused(self):
        # Incompressible payload well over the cap.
        import os
        rows = [{"id": str(i), "payload_json": os.urandom(4096).hex(),
                 "_watermark": i} for i in range(2000)]
        with self.assertRaises(ValueError):
            encode_batch("source_record", rows, 0, 4000)
        self.assertGreater(MAX_BATCH_BYTES, 0)


if __name__ == "__main__":
    unittest.main()
