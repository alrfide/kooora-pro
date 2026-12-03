"""Unit: Arabic search expansion (daily audit cycle 111, 2026-12-03).

The site is Arabic-first (Arabic UI, Arabic display names via
teams-ar.json + LEAGUE_NAMES in app.js) yet /api/search only matched
Latin stored names, so an Arabic query such as «ارسنال» or «ميسي»
always returned zero results even though the search overlay sends the
query verbatim. The fix expands an Arabic query to the Latin names
whose Arabic display name matches, using the two name maps the site
already ships -- no invented transliterations, so Arabic player
queries honestly stay empty: no Arabic player-name source exists in
the repo.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.api.arabic_names import (  # noqa: E402
    arabic_names,
    contains_arabic,
    fold_arabic,
)


class FoldArabicTests(unittest.TestCase):
    def test_alef_variants_normalize(self):
        self.assertEqual(fold_arabic("أرسنال"), fold_arabic("ارسنال"))
        self.assertEqual(fold_arabic("إنجلترا"), fold_arabic("انجلترا"))
        self.assertEqual(fold_arabic("آسيا"), fold_arabic("اسيا"))

    def test_teh_marbuta_and_alef_maksura(self):
        self.assertEqual(fold_arabic("المدينة"), fold_arabic("المدينه"))
        self.assertEqual(fold_arabic("موسى"), fold_arabic("موسي"))

    def test_tashkeel_and_tatweel_stripped(self):
        self.assertEqual(fold_arabic("مُحَمَّد"), fold_arabic("محمد"))
        self.assertEqual(fold_arabic("مـحـمـد"), fold_arabic("محمد"))

    def test_latin_folding_unchanged(self):
        self.assertEqual(fold_arabic("Mbappé"), "mbappe")
        self.assertEqual(fold_arabic("Arsenal"), "arsenal")


class ContainsArabicTests(unittest.TestCase):
    def test_detects_arabic(self):
        self.assertTrue(contains_arabic("ارسنال"))
        self.assertTrue(contains_arabic("arsenal ارسنال"))

    def test_latin_only_is_not_arabic(self):
        self.assertFalse(contains_arabic("arsenal"))
        self.assertFalse(contains_arabic(""))


class ArabicNamesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names = arabic_names()

    def test_real_maps_loaded(self):
        # The maps are the shipped sources of truth; the loader must
        # find them, not silently degrade to empty.
        self.assertGreaterEqual(len(self.names.teams), 300)
        self.assertEqual(len(self.names.leagues), 22)
        self.assertEqual(self.names.teams.get("Arsenal"), "آرسنال")
        self.assertEqual(self.names.teams.get("AS Roma"), "روما")
        self.assertEqual(self.names.leagues.get("eng.1")[1], "الدوري الإنجليزي الممتاز")

    def test_expand_exact_team(self):
        latin = [term for term, _ in self.names.expand("ارسنال")]
        self.assertIn("Arsenal", latin)

    def test_expand_shortform_team(self):
        latin = [term for term, _ in self.names.expand("روما")]
        self.assertIn("AS Roma", latin)
        latin = [term for term, _ in self.names.expand("ميلان")]
        self.assertIn("AC Milan", latin)

    def test_expand_league(self):
        latin = [term for term, _ in self.names.expand("الدوري الإنجليزي")]
        self.assertIn("Premier League", latin)

    def test_expand_generic_word_stays_bounded(self):
        expanded = self.names.expand("الدوري")
        self.assertTrue(1 <= len(expanded) <= 20)
        self.assertIn("Premier League", [term for term, _ in expanded])

    def test_expand_latin_query_is_empty(self):
        self.assertEqual(self.names.expand("arsenal"), [])

    def test_expand_player_arabic_is_empty(self):
        # No Arabic player-name source exists in the repo; inventing
        # transliterations would violate real-data-only, so «ميسي»
        # honestly expands to nothing.
        self.assertEqual(self.names.expand("ميسي"), [])

    def test_arabic_rank_exact_beats_substring(self):
        self.assertEqual(
            self.names.rank_result(
                {"type": "team", "name": "Arsenal"}, "ارسنال"), 0)
        self.assertEqual(
            self.names.rank_result(
                {"type": "team", "name": "Manchester City"}, "مانشستر"), 1)
        # A team with no Arabic name on file (Arsenal de Sarandi is
        # absent from teams-ar.json) has no Arabic rank; the Latin
        # pass still finds it, ranked by the Latin needle.
        self.assertEqual(
            self.names.rank_result(
                {"type": "team", "name": "Arsenal de Sarandi"}, "ارسنال"), 4)
        # The league name starts with the two-word query, so it ranks
        # 2 (name-prefix, same rule as _search_rank), not 3.
        self.assertEqual(
            self.names.rank_result(
                {"type": "league", "name": "Premier League"},
                "الدوري الانجليزي"), 2)
        self.assertEqual(
            self.names.rank_result(
                {"type": "match", "home": "Arsenal", "away": "Chelsea",
                 "league": "Premier League"}, "ارسنال"), 0)
        self.assertEqual(
            self.names.rank_result(
                {"type": "team", "name": "Real Madrid"}, "ارسنال"), 4)


if __name__ == "__main__":
    unittest.main()
