"""ESPN scoreboard venue: the live window must carry the stadium.

Regression found in audit cycle 107 (2026-12-03): the Search Console
structured-data fix (location on match pages) had silently lost its
coverage in sqlite mode — 0/8 sampled Premier League match pages and
0/5 more across La Liga / Serie A / Bundesliga carried a location in
their JSON-LD, because _team_venue_map() can only fill venues the
canonical store knows, and the sqlite canonical store is nearly empty
(102 entities) while Neon is frozen. The ESPN scoreboard payload
already ships the venue for every event
(competitions[0].venue = {fullName, address{city, country}} — verified
live 2026-12-03: Stamford Bridge, Anfield, The MKM Stadium), but
parse_scoreboard dropped it. These tests pin the venue onto the parsed
record (dict shape, same as parse_summary's venue) so save_match
persists it and match_jsonld renders a location without any canonical
row. No invented data: a missing venue stays missing.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "services" / "api"))

from services.api.providers import espn  # noqa: E402
from services.api import seo_pages  # noqa: E402


def _event(event_id, home, away, venue=None):
    competition = {
        "status": {"type": {"state": "post", "completed": True},
                   "period": 2},
        "competitors": [
            {"homeAway": "home", "team": {"displayName": home},
             "score": "2"},
            {"homeAway": "away", "team": {"displayName": away},
             "score": "1"},
        ],
        "date": "2026-12-03T20:00:00Z",
    }
    if venue is not None:
        competition["venue"] = venue
    return {"id": str(event_id), "date": "2026-12-03T20:00:00Z",
            "competitions": [competition]}


def _payload(*events):
    return {"events": list(events)}


class ScoreboardVenueTests(unittest.TestCase):
    def test_venue_carried_with_city_and_country(self):
        records = espn.parse_scoreboard(_payload(_event(
            401879221, "Chelsea", "Crystal Palace",
            {"id": "249", "fullName": "Stamford Bridge",
             "address": {"city": "London", "country": "England"}})),
            "eng.1")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["venue"],
                         {"name": "Stamford Bridge",
                          "city": "London", "country": "England"})

    def test_venue_short_name_falls_back_when_no_full_name(self):
        records = espn.parse_scoreboard(_payload(_event(
            401879219, "Liverpool", "Sunderland",
            {"id": "192", "shortName": "Anfield",
             "address": {"city": "Liverpool", "country": "England"}})),
            "eng.1")
        self.assertEqual(records[0]["venue"]["name"], "Anfield")

    def test_venue_without_address_still_carries_name(self):
        records = espn.parse_scoreboard(_payload(_event(
            401879220, "Hull City", "Nottingham Forest",
            {"id": "3670", "fullName": "The MKM Stadium"})),
            "eng.1")
        self.assertEqual(records[0]["venue"]["name"], "The MKM Stadium")
        self.assertIsNone(records[0]["venue"].get("city"))

    def test_missing_venue_stays_missing(self):
        records = espn.parse_scoreboard(
            _payload(_event(401879218, "Everton", "Brighton")), "eng.1")
        self.assertNotIn("venue", records[0])

    def test_empty_venue_object_stays_missing(self):
        records = espn.parse_scoreboard(_payload(_event(
            401879217, "Everton", "Brighton", {})), "eng.1")
        self.assertNotIn("venue", records[0])

    def test_jsonld_location_from_scoreboard_venue(self):
        records = espn.parse_scoreboard(_payload(_event(
            401879221, "Chelsea", "Crystal Palace",
            {"id": "249", "fullName": "Stamford Bridge",
             "address": {"city": "London", "country": "England"}})),
            "eng.1")
        node = seo_pages.match_jsonld(records[0], "https://kooora-pro.example")
        self.assertEqual(node["location"],
                         {"@type": "Place", "name": "Stamford Bridge",
                          "address": "London, England"})


if __name__ == "__main__":
    unittest.main()
