"""Rankings season scope: /api/stats/rankings must default to the
current season instead of mixing every stored season.

Regression found in audit cycle 116 (2026-12-03): the live team
ranking for Bundesliga counted 1,323 finished matches across all
stored seasons — Bayern Munich 136 played / 314 points, Heidenheim
102, St. Pauli 68 — plus duplicate spellings as separate rows
('FC Bayern München' 11 played beside 'Bayern Munich'), while the
live standings for the same league show 18 teams. The endpoint is
API-only (the frontend never calls it), so the fix changes the
default scope, not a rendered page: `season` defaults to the current
season (1 July – 30 June), `season=all` keeps the old all-seasons
behaviour explicitly, and `season=YYYY` / `YYYY-YY` scopes one
season. A match with no kickoff date cannot be placed in a season,
so it is excluded from scoped rankings but still counted by
`season=all`.
"""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "services" / "api"))

from services.api.rankings import (  # noqa: E402
    current_season_start, parse_season, season_label)


class SeasonWindowTests(unittest.TestCase):
    def test_current_season_starts_in_july(self):
        # December belongs to the season that started in July.
        self.assertEqual(parse_season("", date(2026, 12, 3)),
                         ("2026-07-01", "2027-07-01"))
        self.assertEqual(parse_season("current", date(2026, 12, 3)),
                         ("2026-07-01", "2027-07-01"))

    def test_spring_belongs_to_previous_july(self):
        self.assertEqual(parse_season(None, date(2026, 3, 15)),
                         ("2025-07-01", "2026-07-01"))

    def test_july_first_is_the_new_season(self):
        self.assertEqual(parse_season("", date(2026, 7, 1)),
                         ("2026-07-01", "2027-07-01"))
        self.assertEqual(parse_season("", date(2026, 6, 30)),
                         ("2025-07-01", "2026-07-01"))

    def test_all_returns_no_window(self):
        self.assertIsNone(parse_season("all", date(2026, 12, 3)))
        self.assertIsNone(parse_season("ALL", date(2026, 12, 3)))

    def test_plain_year(self):
        self.assertEqual(parse_season("2025", date(2026, 12, 3)),
                         ("2025-07-01", "2026-07-01"))

    def test_year_pair_forms(self):
        self.assertEqual(parse_season("2026-27", date(2026, 12, 3)),
                         ("2026-07-01", "2027-07-01"))
        self.assertEqual(parse_season("2025/26", date(2026, 12, 3)),
                         ("2025-07-01", "2026-07-01"))

    def test_mismatched_year_pair_rejected(self):
        with self.assertRaises(ValueError):
            parse_season("2026-28", date(2026, 12, 3))

    def test_garbage_rejected(self):
        for bad in ("foo", "26", "2026-2", "2026-27-28", "2026-"):
            with self.assertRaises(ValueError, msg=bad):
                parse_season(bad, date(2026, 12, 3))

    def test_current_season_start(self):
        self.assertEqual(current_season_start(date(2026, 12, 3)), 2026)
        self.assertEqual(current_season_start(date(2027, 5, 1)), 2026)
        self.assertEqual(current_season_start(date(2027, 7, 1)), 2027)

    def test_season_label(self):
        self.assertEqual(season_label(2026), "2026-27")
        self.assertEqual(season_label(1999), "1999-00")


if __name__ == "__main__":
    unittest.main()
