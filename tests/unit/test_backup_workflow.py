"""Regression: the daily backup must dump with a pg_dump >= the Neon server.

The scheduled backup failed on its first run (2026-11-29 10:10Z) with
``pg_dump: error: aborting because of server version mismatch`` —
server 18.7, pg_dump 16.16 — because backup.yml pinned
``postgres:16-alpine`` while Neon runs PostgreSQL 18. pg_dump refuses
to dump a newer major, so the only backup of the persistent store
never succeeded. Pin the guard to the Neon server major (18); when
Neon moves to a new major, update this test AND the workflow tag
together — that coupling is the point.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "backup.yml"

# Neon server major version (verified live 2026-11-29: server 18.7).
NEON_PG_MAJOR = 18


class BackupWorkflowTests(unittest.TestCase):
    def test_pg_dump_image_matches_neon_major(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        images = re.findall(r"postgres:(\d+)[-\w]*", text)
        self.assertTrue(images, "backup.yml must reference a postgres image")
        for tag in images:
            self.assertEqual(
                int(tag), NEON_PG_MAJOR,
                f"pg_dump image major {tag} != Neon server major "
                f"{NEON_PG_MAJOR} — pg_dump aborts on a newer server",
            )

    def test_no_stale_blocked_comment(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn(
            "signup pending", text,
            "backup.yml still claims the persistent store is pending — "
            "Neon has been connected since the 2026-11-29 cutover",
        )


if __name__ == "__main__":
    unittest.main()
