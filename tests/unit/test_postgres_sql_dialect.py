"""PostgreSQL dialect guardrails for the primary store (Iteration 48).

Regression: services/workers/sync_player_data.py queried finished
matches with a literal LIKE pattern — ``id LIKE 'espn-%'``. SQLite
tolerates the bare ``%``; psycopg parses ``%`` as a placeholder start
and raised ``ProgrammingError: only '%s', '%b', '%t' are allowed as
placeholders, got '%'``. The crash only ever fired on PostgreSQL, so it
surfaced in the GitHub Actions persistent-store step (run 46233423083,
2026-11-29) while every local/SQLite run stayed green. LIKE patterns
must always be passed as parameters.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.api.db import translate_postgres

# A LIKE keyword followed by a quoted literal that contains %: a bare
# percent inside the SQL text, which psycopg rejects as a placeholder.
_LITERAL_LIKE_PERCENT = re.compile(r"LIKE\s+'[^']*%", re.IGNORECASE)


class PostgresDialectTests(unittest.TestCase):
    def test_parameterized_like_translates_to_single_placeholder(self):
        statement = (
            "SELECT id,payload FROM matches WHERE id LIKE ? "
            "AND status IN ('FT','AET','PEN') ORDER BY kickoff"
        )
        translated = translate_postgres(statement)
        self.assertIn("ILIKE %s", translated)
        self.assertEqual(translated.count("%"), 1,
                         "translated LIKE must carry exactly one %s "
                         "and no other bare %")

    def test_literal_like_percent_is_rejected_by_translator_contract(self):
        # Document the crash, don't fix it in the translator: a literal
        # LIKE pattern is invalid input for the Postgres path.
        statement = "SELECT id FROM matches WHERE id LIKE 'espn-%'"
        translated = translate_postgres(statement)
        self.assertIn("%", translated.replace("%s", ""),
                      "a literal 'espn-%' survives translation with a "
                      "bare % — this is what psycopg rejects")

    def test_no_literal_like_percent_in_service_sql(self):
        offenders = []
        for path in sorted((ROOT / "services").rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            for lineno, line in enumerate(
                    path.read_text(encoding="utf-8").splitlines(), 1):
                if _LITERAL_LIKE_PERCENT.search(line):
                    offenders.append(
                        f"{path.relative_to(ROOT)}:{lineno}: {line.strip()}")
        self.assertEqual(
            offenders, [],
            "LIKE patterns must be parameters, never literals with % "
            "(psycopg rejects bare % on PostgreSQL):\n" + "\n".join(offenders))

    def test_sync_player_data_has_no_like_filter(self):
        # Cycle 150 (2026-12-04): the id-prefix LIKE filter is gone —
        # the worker now selects every finished match and resolves the
        # ESPN event id in Python (from the id itself, or from
        # payload['sources']['espn'] for matches first stored by
        # another provider). No LIKE remains, so the psycopg bare-%
        # hazard of run 46233423083 cannot recur in this file at all.
        src = (ROOT / "services" / "workers" / "sync_player_data.py"
               ).read_text(encoding="utf-8")
        self.assertNotIn("LIKE 'espn-%'", src)
        self.assertNotIn("LIKE ?", src)
        self.assertNotRegex(src, r"\bLIKE\b")
        self.assertIn("_espn_event_id", src)
        self.assertIn("sources", src)


if __name__ == "__main__":
    unittest.main()
