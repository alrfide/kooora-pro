"""SportsEvent JSON-LD completeness (Search Console structured data).

Google flagged stored match pages for a missing "location" (critical)
plus missing performer / image / description. Every added field must
come from the stored record itself or from the canonical store —
never invented: "offers" (no ticket sales exist) and "endDate" (no
real full-time timestamp is recorded) stay absent on purpose.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-jsonld-unit.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH", str(TMP / "kooora-jsonld-unit-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api import seo_pages  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402

BASE = "https://kooora-pro.example"
HISTORY_MATCH = {
    "id": "football-json-en.1-2022-08-05-crystal-palace-vs-arsenal",
    "league": "Premier League", "country": "England",
    "home": "Crystal Palace", "away": "Arsenal",
    "home_score": 0, "away_score": 2, "status": "FT", "minute": 90,
    "kickoff": "2022-08-05T20:00:00Z", "source": "football-json",
    "demo": False, "events": [],
}


class MatchJsonLdTests(unittest.TestCase):
    def test_description_built_from_record_facts(self):
        node = seo_pages.match_jsonld(HISTORY_MATCH, BASE)
        self.assertIn("Crystal Palace ضد Arsenal", node["description"])
        self.assertIn("Premier League", node["description"])
        self.assertIn("0 - 2", node["description"])
        self.assertIn("2022-08-05", node["description"])
        # the JSON-LD description is the page's own meta description
        self.assertEqual(node["description"], seo_pages.match_description(HISTORY_MATCH))

    def test_performer_mirrors_the_two_teams(self):
        node = seo_pages.match_jsonld(HISTORY_MATCH, BASE)
        self.assertEqual(node["performer"], [node["homeTeam"], node["awayTeam"]])
        self.assertEqual([p["name"] for p in node["performer"]],
                         ["Crystal Palace", "Arsenal"])

    def test_no_fabricated_offers_or_end_date(self):
        node = seo_pages.match_jsonld(HISTORY_MATCH, BASE)
        self.assertNotIn("offers", node)
        self.assertNotIn("endDate", node)

    def test_image_uses_real_logos_when_present(self):
        match = dict(HISTORY_MATCH, home_logo="https://cdn.example/cp.png",
                     away_logo="https://cdn.example/ars.png")
        node = seo_pages.match_jsonld(match, BASE)
        self.assertEqual(node["image"],
                         ["https://cdn.example/cp.png", "https://cdn.example/ars.png"])

    def test_image_falls_back_to_the_served_site_icon(self):
        node = seo_pages.match_jsonld(HISTORY_MATCH, BASE)
        self.assertEqual(node["image"], [BASE + "/icons/icon-512.png"])
        node = seo_pages.match_jsonld(HISTORY_MATCH, "")
        self.assertEqual(node["image"], ["/icons/icon-512.png"])
        match = dict(HISTORY_MATCH, home_logo="https://cdn.example/cp.png")
        node = seo_pages.match_jsonld(match, BASE)
        self.assertEqual(node["image"], ["https://cdn.example/cp.png"])

    def test_location_from_string_venue_plus_sibling_location(self):
        match = dict(HISTORY_MATCH, venue="Selhurst Park",
                     venue_location="South Norwood, London, England")
        node = seo_pages.match_jsonld(match, BASE)
        self.assertEqual(node["location"],
                         {"@type": "Place", "name": "Selhurst Park",
                          "address": "South Norwood, London, England"})

    def test_location_from_dict_venue_city_country(self):
        match = dict(HISTORY_MATCH,
                     venue={"name": "Emirates Stadium", "city": "London",
                            "country": "England"})
        node = seo_pages.match_jsonld(match, BASE)
        self.assertEqual(node["location"],
                         {"@type": "Place", "name": "Emirates Stadium",
                          "address": "London, England"})

    def test_location_from_dict_venue_location_key(self):
        match = dict(HISTORY_MATCH,
                     venue={"name": "San Siro", "location": "Milan, Italy"})
        node = seo_pages.match_jsonld(match, BASE)
        self.assertEqual(node["location"]["address"], "Milan, Italy")

    def test_location_absent_without_any_venue_data(self):
        node = seo_pages.match_jsonld(HISTORY_MATCH, BASE)
        self.assertNotIn("location", node)

    def test_scheduled_match_description_and_status(self):
        match = dict(HISTORY_MATCH, status="NS", home_score=None, away_score=None)
        node = seo_pages.match_jsonld(match, BASE)
        self.assertEqual(node["eventStatus"], "https://schema.org/EventScheduled")
        self.assertIn("لم تُسجَّل نتيجة بعد", node["description"])


class MatchVenueEnrichmentTests(unittest.TestCase):
    def setUp(self):
        self.db = Path(tempfile.mkdtemp()) / "canonical.db"
        store = CanonicalStore(self.db, backend="sqlite")
        store.ensure_entity(
            "team", "Crystal Palace",
            {"venue": "Selhurst Park",
             "venue_location": "South Norwood, London, England",
             "aliases": ["Palace"], "source": "thesportsdb"},
            entity_id="team:crystal-palace")
        store.ensure_entity(
            "team", "Arsenal",
            {"venue": "Emirates Stadium", "aliases": ["Arsenal FC"],
             "source": "thesportsdb"},
            entity_id="team:arsenal")
        self._old_db = server.CANONICAL_DB
        server.CANONICAL_DB = self.db
        server._VENUE_MAP.update(at=0.0, map={})
        server._BADGE_KEY_MEMO.clear()

    def tearDown(self):
        server.CANONICAL_DB = self._old_db
        server._VENUE_MAP.update(at=0.0, map={})
        server._BADGE_KEY_MEMO.clear()

    def test_missing_venue_filled_from_home_team_stadium(self):
        out = server._enrich_match_venue(dict(HISTORY_MATCH))
        self.assertEqual(out["venue"], "Selhurst Park")
        self.assertEqual(out["venue_location"],
                         "South Norwood, London, England")
        # …and the JSON-LD built from the enriched record has a location
        node = seo_pages.match_jsonld(out, BASE)
        self.assertEqual(node["location"]["name"], "Selhurst Park")
        self.assertEqual(node["location"]["address"],
                         "South Norwood, London, England")

    def test_enrichment_never_mutates_the_shared_record(self):
        match = dict(HISTORY_MATCH)
        server._enrich_match_venue(match)
        self.assertNotIn("venue", match)

    def test_existing_venue_is_never_overwritten(self):
        match = dict(HISTORY_MATCH, venue="Wembley Stadium")
        out = server._enrich_match_venue(match)
        self.assertIs(out, match)

    def test_venue_without_location_in_canonical(self):
        match = dict(HISTORY_MATCH, home="Arsenal FC", away="Chelsea")
        out = server._enrich_match_venue(match)
        self.assertEqual(out["venue"], "Emirates Stadium")
        self.assertNotIn("venue_location", out)

    def test_unknown_home_team_passes_through(self):
        match = dict(HISTORY_MATCH, home="Unknown Rovers")
        out = server._enrich_match_venue(match)
        self.assertIs(out, match)

    def test_atletico_mg_venue_from_static_fallback(self):
        # Audit cycle 101: the weekly TheSportsDB sync provably cannot
        # resolve Atlético Mineiro (no stored spelling yields idTeam
        # 134299), so no canonical row exists for the club in a fresh
        # store and the venue map stayed empty for it — the live GSC
        # location check failed (76/77). The static fallback carries
        # the provider's own verified fields (Arena MRV, Belo
        # Horizonte, Brazil); store data still wins when a row exists.
        match = dict(HISTORY_MATCH, home="Atlético-MG",
                     away="Vasco da Gama")
        out = server._enrich_match_venue(match)
        self.assertEqual(out["venue"], "Arena MRV")
        self.assertEqual(out["venue_location"], "Belo Horizonte, Brazil")
        node = seo_pages.match_jsonld(out, BASE)
        self.assertEqual(node["location"]["name"], "Arena MRV")
        self.assertEqual(node["location"]["address"],
                         "Belo Horizonte, Brazil")

    def test_atletico_mineiro_legal_name_spelling_same_venue(self):
        match = dict(HISTORY_MATCH, home="Atlético Mineiro",
                     away="Vasco da Gama")
        out = server._enrich_match_venue(match)
        self.assertEqual(out["venue"], "Arena MRV")
        self.assertEqual(out["venue_location"], "Belo Horizonte, Brazil")

    def test_static_fallback_never_overrides_canonical_row(self):
        store = CanonicalStore(self.db, backend="sqlite")
        store.ensure_entity(
            "team", "Atlético Mineiro",
            {"venue": "Test Stadium", "venue_location": "Test City",
             "aliases": ["Atlético-MG"], "source": "thesportsdb"},
            entity_id="team:atletico-mineiro-test")
        server._VENUE_MAP.update(at=0.0, map={})
        match = dict(HISTORY_MATCH, home="Atlético-MG",
                     away="Vasco da Gama")
        out = server._enrich_match_venue(match)
        self.assertEqual(out["venue"], "Test Stadium")
        self.assertEqual(out["venue_location"], "Test City")


if __name__ == "__main__":
    unittest.main()
