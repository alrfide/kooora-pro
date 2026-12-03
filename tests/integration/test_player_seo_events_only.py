"""Player SEO page for scorers known only from stored goal events
(audit cycle 121, follow-on to the cycle-120 record-events fix).

Live symptom 2026-12-03: the Bundesliga top scorer N. Fullkrug
(11 goals, SV Werder Bremen) has a profile, search hits and catalog
entries since cycle 120 — but his SEO page /player/<slug> 404s, so
the live smoke check "player SEO page carries its title" fails
(120/121) and Google loses the title/description on every
events-only scorer's deep link. Root cause: seo_pages
.build_player_index seeds slots from ESPN lineup records only, and
serve_player_page 404s on a missing slot (and calls
build_player_profile without extra_events, so the profile would be
None even with a slot).

The fix: build_player_index accepts optional ``extra_events`` rows
from the primary events table and seeds a slot for each (player,
team) pair missing from lineups — appearances stay 0 (no lineup
appearance is recorded, so player_qualifies stays False and the
sitemap keeps excluding them, exactly the protection cycle 120
noted), goals are counted from goal events, lastmod follows the
event's match kickoff. _seo_context and collect_sitemap_groups pass
the stored rows; team_hub keeps the old call (no extra_events), so
app hub squads are untouched. serve_player_page passes the scoped
rows to build_player_profile. render_player_page tells the truth
about the thin page (known from stored goals only, noindex) and
lists the recorded goals from the profile history.

TDD: the index/sitemap/render tests fail on the old code (no slot /
sitemap exclusion untestable / wrong banner) and pass on the new;
the HTTP tests fail with 404 on the old code.
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
from services.api import player_data, seo_pages  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402
from services.api.providers import openligadb  # noqa: E402
import server  # noqa: E402


def _extra_event(player, team, kind="goal", minute=21, match_id="m1"):
    return {"id": f"extra-{player}-{minute}", "match_id": match_id,
            "minute": minute, "type": kind, "detail": "Goal",
            "team": team, "player": player, "source": "openligadb"}


def _match_record(match_id="m1"):
    return {"id": match_id, "home": "Bayern Munich",
            "away": "VfB Stuttgart", "home_score": 4, "away_score": 1,
            "status": "FT", "minute": 90,
            "kickoff": "2026-08-28T18:30:00Z", "league": "Bundesliga",
            "country": "Germany", "source": "openligadb", "demo": False,
            "events": []}


def _openligadb_payload():
    """Same live-shaped payload as test_events_only_player_profile."""
    return [{
        "matchID": 83156, "matchDateTimeUTC": "2026-08-28T18:30:00Z",
        "matchIsFinished": True,
        "team1": {"teamName": "Bayern Munich", "teamIconUrl": ""},
        "team2": {"teamName": "VfB Stuttgart", "teamIconUrl": ""},
        "matchResults": [{"resultTypeID": 2, "pointsTeam1": 4,
                          "pointsTeam2": 1}],
        "goals": [
            {"goalID": 146249, "scoreTeam1": 1, "scoreTeam2": 0,
             "matchMinute": 21, "goalGetterName": "D. Upamecano",
             "isPenalty": False, "isOwnGoal": False},
            {"goalID": 146252, "scoreTeam1": 1, "scoreTeam2": 1,
             "matchMinute": 52, "goalGetterName": "J. Vagnoman",
             "isPenalty": False, "isOwnGoal": False},
            {"goalID": 146253, "scoreTeam1": 2, "scoreTeam2": 1,
             "matchMinute": 55, "goalGetterName": "M. Olise",
             "isPenalty": False, "isOwnGoal": False},
            {"goalID": 146254, "scoreTeam1": 3, "scoreTeam2": 1,
             "matchMinute": 57, "goalGetterName": "J. Vagnoman",
             "isPenalty": False, "isOwnGoal": True},
            {"goalID": 146255, "scoreTeam1": 4, "scoreTeam2": 1,
             "matchMinute": 78, "goalGetterName": "H. Kane",
             "isPenalty": True, "isOwnGoal": False},
        ],
    }]


def _lineup_record(store, match_id="m1", team="Bayern Munich",
                   name="D. Upamecano", starter=True):
    store.record_source("espn", "lineup", f"{match_id}:{team}", {
        "fixture_id": match_id, "team": team,
        "players": [{"name": name, "starter": starter,
                     "position": "DF", "number": 2}]})


class BuildPlayerIndexExtraEventsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CanonicalStore(Path(self.tmp.name) / "canonical.db")
        self.matches = {"m1": _match_record()}

    def tearDown(self):
        self.tmp.cleanup()

    def test_events_only_player_gets_a_slot(self):
        index = seo_pages.build_player_index(
            self.store, self.matches,
            extra_events=[_extra_event("N. Fullkrug", "SV Werder Bremen",
                                       minute=10),
                          _extra_event("N. Fullkrug", "SV Werder Bremen",
                                       minute=55)])
        pid = seo_pages.player_id_for("N. Fullkrug", "SV Werder Bremen")
        self.assertIn(pid, index)
        slot = index[pid]
        self.assertEqual(slot["name"], "N. Fullkrug")
        self.assertEqual(slot["team"], "SV Werder Bremen")
        self.assertEqual(slot["appearances"], 0)
        self.assertEqual(slot["starts"], 0)
        self.assertEqual(slot["goals"], 2)
        self.assertEqual(slot["lastmod"], "2026-08-28")
        self.assertIsNone(slot["position"])
        # No recorded lineup appearance: the page renders noindex and
        # the sitemap keeps excluding the player (cycle-120 protection).
        self.assertFalse(seo_pages.player_qualifies(slot))

    def test_events_only_player_absent_without_extra_events(self):
        index = seo_pages.build_player_index(self.store, self.matches)
        pid = seo_pages.player_id_for("N. Fullkrug", "SV Werder Bremen")
        self.assertNotIn(pid, index)

    def test_lineup_slot_untouched_by_extra_events(self):
        _lineup_record(self.store)
        index = seo_pages.build_player_index(
            self.store, self.matches,
            extra_events=[_extra_event("D. Upamecano", "Bayern Munich")])
        pid = seo_pages.player_id_for("D. Upamecano", "Bayern Munich")
        slot = index[pid]
        self.assertEqual(slot["appearances"], 1)
        self.assertEqual(slot["starts"], 1)
        self.assertEqual(slot["position"], "DF")
        self.assertIsNone(slot.get("goals"))
        self.assertTrue(seo_pages.player_qualifies(slot))

    def test_card_only_player_gets_a_slot_with_zero_goals(self):
        index = seo_pages.build_player_index(
            self.store, self.matches,
            extra_events=[_extra_event("J. Vagnoman", "VfB Stuttgart",
                                       kind="yellow_card", minute=30)])
        pid = seo_pages.player_id_for("J. Vagnoman", "VfB Stuttgart")
        self.assertIn(pid, index)
        self.assertEqual(index[pid]["goals"], 0)
        self.assertFalse(seo_pages.player_qualifies(index[pid]))

    def test_event_for_unknown_match_still_seeds_without_lastmod(self):
        index = seo_pages.build_player_index(
            self.store, self.matches,
            extra_events=[_extra_event("N. Fullkrug", "SV Werder Bremen",
                                       match_id="missing")])
        pid = seo_pages.player_id_for("N. Fullkrug", "SV Werder Bremen")
        self.assertIn(pid, index)
        self.assertIsNone(index[pid]["lastmod"])


class RenderPlayerPageEventsOnlyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CanonicalStore(Path(self.tmp.name) / "canonical.db")
        self.matches = {"m1": _match_record()}

    def tearDown(self):
        self.tmp.cleanup()

    def _events_only_page(self):
        events = [_extra_event("N. Fullkrug", "SV Werder Bremen",
                               minute=10),
                  _extra_event("N. Fullkrug", "SV Werder Bremen",
                               minute=55)]
        index = seo_pages.build_player_index(self.store, self.matches,
                                             extra_events=events)
        pid = seo_pages.player_id_for("N. Fullkrug", "SV Werder Bremen")
        profile = player_data.build_player_profile(
            self.store, self.matches, "N. Fullkrug",
            "SV Werder Bremen", extra_events=events)
        return seo_pages.render_player_page("", profile, index[pid])

    def test_events_only_page_carries_title_and_goals_noindex(self):
        html, noindex = self._events_only_page()
        self.assertTrue(noindex)
        self.assertIn("N. Fullkrug", html)
        self.assertIn("SV Werder Bremen", html)
        self.assertIn("<b>2</b> أهداف", html)
        self.assertIn("noindex", html)

    def test_events_only_banner_names_stored_goals_not_lineups(self):
        html, _ = self._events_only_page()
        self.assertIn("أهداف مخزّنة", html)
        self.assertNotIn("ضمن تشكيلات مخزّنة", html)

    def test_goals_section_lists_goal_minutes(self):
        html, _ = self._events_only_page()
        self.assertIn("الأهداف", html)
        self.assertIn("10′", html)
        self.assertIn("55′", html)

    def test_squad_only_lineup_player_keeps_old_banner(self):
        _lineup_record(self.store, name="Bench Player", starter=False)
        index = seo_pages.build_player_index(self.store, self.matches)
        pid = seo_pages.player_id_for("Bench Player", "Bayern Munich")
        profile = player_data.build_player_profile(
            self.store, self.matches, "Bench Player", "Bayern Munich")
        html, noindex = seo_pages.render_player_page("", profile,
                                                     index[pid])
        self.assertTrue(noindex)
        self.assertIn("ضمن تشكيلات مخزّنة", html)
        self.assertNotIn("أهداف مخزّنة", html)

    def test_qualifying_player_has_no_thin_banner(self):
        _lineup_record(self.store)
        index = seo_pages.build_player_index(self.store, self.matches)
        pid = seo_pages.player_id_for("D. Upamecano", "Bayern Munich")
        profile = player_data.build_player_profile(
            self.store, self.matches, "D. Upamecano", "Bayern Munich")
        html, noindex = seo_pages.render_player_page("", profile,
                                                     index[pid])
        self.assertFalse(noindex)
        self.assertNotIn("ضمن تشكيلات مخزّنة", html)
        self.assertNotIn("أهداف مخزّنة", html)


class RenderTeamPageEventsOnlyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CanonicalStore(Path(self.tmp.name) / "canonical.db")
        self.matches = {"m1": _match_record()}

    def tearDown(self):
        self.tmp.cleanup()

    def test_events_only_scorer_joins_squad_with_goals(self):
        _lineup_record(self.store)
        events = [_extra_event("H. Kane", "Bayern Munich", minute=10),
                  _extra_event("H. Kane", "Bayern Munich", minute=55)]
        index = seo_pages.build_player_index(self.store, self.matches,
                                             extra_events=events)
        team = {"id": "team:bayern-munich", "slug": "bayern-munich",
                "name": "Bayern Munich", "country": "Germany",
                "logo": None, "matches": [self.matches["m1"]],
                "real_matches": 1, "lastmod": "2026-08-28",
                "leagues": {"Bundesliga": "Bundesliga"}}
        html, noindex = seo_pages.render_team_page("", team, index)
        self.assertFalse(noindex)
        self.assertIn("التشكيلة (من التشكيلات والأحداث المخزّنة)", html)
        self.assertIn("H. Kane", html)
        self.assertIn("0 مشاركة · 2 أهداف", html)
        # Events-only players are not linked (they do not qualify).
        self.assertNotIn("/player/h-kane--bayern-munich", html)
        # The lineup player keeps the old row and link.
        self.assertIn("/player/d-upamecano--bayern-munich", html)

    def test_lineup_only_team_keeps_old_header(self):
        _lineup_record(self.store)
        index = seo_pages.build_player_index(self.store, self.matches)
        team = {"id": "team:bayern-munich", "slug": "bayern-munich",
                "name": "Bayern Munich", "country": "Germany",
                "logo": None, "matches": [self.matches["m1"]],
                "real_matches": 1, "lastmod": "2026-08-28",
                "leagues": {"Bundesliga": "Bundesliga"}}
        html, _ = seo_pages.render_team_page("", team, index)
        self.assertIn("التشكيلة (من التشكيلات المخزّنة)", html)
        self.assertNotIn("والأحداث", html)


class SitemapExcludesEventsOnlyPlayersTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CanonicalStore(Path(self.tmp.name) / "canonical.db")
        self.primary = primary_db.PrimaryStore(
            str(Path(self.tmp.name) / "primary.db"))
        with self.primary.connect() as conn:
            conn.executescript(self.primary.schema_sql())
            server.save_match(conn, _match_record(), "openligadb")
            conn.execute(
                "INSERT INTO events(id,match_id,minute,type,detail,team,"
                "player,source) VALUES(?,?,?,?,?,?,?,?)",
                ("e1", "m1", 10, "goal", "Goal", "SV Werder Bremen",
                 "N. Fullkrug", "openligadb"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_events_only_player_excluded_but_counted_thin(self):
        with self.primary.connect() as conn:
            groups = seo_pages.collect_sitemap_groups(
                conn, self.store, {"league_ids": [], "team_ids": [],
                                   "match_rows": []})
        pid = seo_pages.player_id_for("N. Fullkrug", "SV Werder Bremen")
        self.assertNotIn("/player/" + pid,
                         [path for path, *_ in groups["players"]])
        self.assertGreaterEqual(groups["stats"]["players_excluded"], 1)


class EventsOnlyPlayerSeoHttpTests(unittest.TestCase):
    """End to end over live HTTP on an isolated store seeded only with
    an OpenLigaDB record (fix 1 persists its events); the canonical
    store holds no player entities at all."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "events-only-seo.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            record = openligadb.parse_matches(_openligadb_payload(),
                                              "bl1")[0]
            server.save_match(connection, record, "openligadb")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        CanonicalStore(canonical)
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.SEO_CONTEXT_CACHE.update(at=0, data=None)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        server.PRIMARY_STORE = cls._store
        server.CANONICAL_DB = cls._canonical
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.SEO_CONTEXT_CACHE.update(at=0, data=None)
        cls._folder.cleanup()

    def setUp(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        server.SEO_CONTEXT_CACHE.update(at=0, data=None)

    def _get(self, path):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}{path}",
                    timeout=10) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode("utf-8")

    def test_seo_page_serves_events_only_scorer(self):
        status, html = self._get("/player/d-upamecano--bayern-munich")
        self.assertEqual(status, 200, html[:400])
        self.assertIn("D. Upamecano", html)
        self.assertIn("<b>1</b> أهداف", html)
        self.assertIn("21′", html)
        self.assertIn("noindex", html)

    def test_seo_page_wrong_team_still_404s(self):
        status, _ = self._get("/player/d-upamecano--vfb-stuttgart")
        self.assertEqual(status, 404)

    def test_unknown_player_still_404s(self):
        status, _ = self._get("/player/nobody--nowhere")
        self.assertEqual(status, 404)

    def test_sitemap_players_excludes_events_only_scorer(self):
        status, xml = self._get("/sitemap-players.xml")
        self.assertEqual(status, 200)
        self.assertNotIn("d-upamecano--bayern-munich", xml)


if __name__ == "__main__":
    unittest.main()
