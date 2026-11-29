"""Match-logo enrichment from canonical badges.

Stored history records (football-json) carry no home_logo/away_logo,
while the canonical store holds a TheSportsDB badge per club. The
gateway fills ONLY the missing logo fields, keyed by canonical
team_key (aliases included), never overwrites a provider logo, and
never mutates the caller's dicts (provider caches are shared).
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-logo-unit.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-logo-unit-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402

BADGE = "https://cdn.example/arsenal.png"


class MatchLogoEnrichmentTests(unittest.TestCase):
    def setUp(self):
        self.db = Path(tempfile.mkdtemp()) / "canonical.db"
        store = CanonicalStore(self.db, backend="sqlite")
        store.ensure_entity(
            "team", "Arsenal",
            {"badge": BADGE, "aliases": ["Arsenal FC"], "source": "thesportsdb"},
            entity_id="team:arsenal")
        self._old_db = server.CANONICAL_DB
        server.CANONICAL_DB = self.db
        server._BADGE_MAP.update(at=0.0, map={})
        server._BADGE_KEY_MEMO.clear()

    def tearDown(self):
        server.CANONICAL_DB = self._old_db
        server._BADGE_MAP.update(at=0.0, map={})
        server._BADGE_KEY_MEMO.clear()

    def test_missing_logos_filled_via_alias_and_key_variants(self):
        items = [{"id": "m1", "home": "Arsenal FC", "away": "Unknown Rovers",
                  "home_logo": None, "away_logo": None}]
        out = server._enrich_match_logos(items)
        self.assertEqual(out[0]["home_logo"], BADGE)
        self.assertIsNone(out[0]["away_logo"])
        # caller's dict is never mutated
        self.assertIsNone(items[0]["home_logo"])

    def test_existing_provider_logo_is_never_overwritten(self):
        items = [{"id": "m2", "home": "Arsenal", "away": "Arsenal",
                  "home_logo": "https://espn.example/a.png", "away_logo": None}]
        out = server._enrich_match_logos(items)
        self.assertEqual(out[0]["home_logo"], "https://espn.example/a.png")
        self.assertEqual(out[0]["away_logo"], BADGE)

    def test_items_with_both_logos_pass_through_unchanged(self):
        item = {"id": "m3", "home": "Arsenal", "away": "Arsenal",
                "home_logo": "x", "away_logo": "y"}
        out = server._enrich_match_logos([item])
        self.assertIs(out[0], item)


if __name__ == "__main__":
    unittest.main()
