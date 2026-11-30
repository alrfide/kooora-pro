"""Player profile accepts the URL slug as well as the display name
(audit cycle 57).

Live symptom found 2026-11-30 by rotation: the player SEO page links by
slug (``seo_pages.player_id_for``: ``abdallah-sima--lens``), but
``/api/players/profile`` matched the display name only, so
``?player=abdallah-sima`` answered 404 "no persisted player data" while
``?player=Abdallah Sima`` answered 200 with the same stored facts. The
frontend never sends the slug form today (cycles 25-26), so no user
path was broken — but any slug-form link, bookmark or future frontend
change hit a dead endpoint.

The fix resolves the slug to the stored display name
(``player_data.resolve_player_name_by_slug``) only after an exact-name
lookup misses, then retries the profile build with the resolved name.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("DATABASE_PATH", str(TMP / "kooora-profile-slug.db"))
os.environ.setdefault("CANONICAL_DATABASE_PATH",
                      str(TMP / "kooora-profile-slug-canonical.db"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
from services.api import player_data  # noqa: E402
from services.api import seo_pages  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402
import server  # noqa: E402

MATCH = {'id': 'm1', 'home': 'Lens', 'away': 'Nice', 'home_score': 2,
         'away_score': 1, 'status': 'FT', 'kickoff': '2026-11-27T12:15:00Z',
         'league': 'Test League'}


def _lineup(name, team="Lens"):
    return {"fixture_id": "m1", "team": team,
            "players": [{"name": name, "position": "F",
                         "starter": True, "subbed_in": False}]}


def _goal_event(player, team="Lens"):
    return {"id": "e1", "fixture_id": "m1", "type": "goal",
            "player": player, "team": team, "assist": "Helper"}


class SlugResolverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CanonicalStore(Path(self.tmp.name) / "canonical.db")
        self.store.record_source("espn", "lineup", "m1:Lens",
                                 _lineup("Abdallah Sima"))
        self.store.record_source("espn", "event", "e1",
                                 _goal_event("Abdallah Sima"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_slug_resolves_to_display_name(self):
        self.assertEqual(
            player_data.resolve_player_name_by_slug(self.store, "abdallah-sima"),
            "Abdallah Sima")

    def test_display_name_slugifies_to_itself(self):
        self.assertEqual(
            player_data.resolve_player_name_by_slug(self.store, "Abdallah Sima"),
            "Abdallah Sima")

    def test_unknown_slug_returns_none(self):
        self.assertIsNone(
            player_data.resolve_player_name_by_slug(self.store, "no-such-player"))

    def test_team_filter_respected(self):
        self.assertEqual(
            player_data.resolve_player_name_by_slug(
                self.store, "abdallah-sima", team="Lens"),
            "Abdallah Sima")
        self.assertIsNone(
            player_data.resolve_player_name_by_slug(
                self.store, "abdallah-sima", team="Paris"))

    def test_event_only_player_resolves(self):
        self.store.record_source("espn", "event", "e2",
                                 _goal_event("Elye Wahi", team="Nice"))
        self.assertEqual(
            player_data.resolve_player_name_by_slug(self.store, "elye-wahi"),
            "Elye Wahi")

    def test_poison_rows_skipped(self):
        self.store.record_source("espn", "lineup", "m9:Z",
                                 {"fixture_id": "m9", "team": "Z",
                                  "players": "not-a-list"})
        self.assertEqual(
            player_data.resolve_player_name_by_slug(self.store, "abdallah-sima"),
            "Abdallah Sima")


class SlugMirrorTests(unittest.TestCase):
    """The local _slugify must stay in sync with seo_pages.slugify."""

    def test_mirror_agrees_on_sample_names(self):
        names = ["Abdallah Sima", "Elye Wahi", "Dango Ouattara",
                 "Josimar Alcócer", "Kylian Mbappé", "Martin Ødegaard",
                 "Raphinha", "Son Heung-min", "  Padded  Name  "]
        for name in names:
            self.assertEqual(player_data._slugify(name),
                             seo_pages.slugify(name), name)


class ProfileSlugHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._espn_enabled = server.espn_enabled
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "profile.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        canonical_store = CanonicalStore(canonical)
        canonical_store.record_source("espn", "lineup", "m1:Lens",
                                      _lineup("Abdallah Sima"))
        canonical_store.record_source("espn", "event", "e1",
                                      _goal_event("Abdallah Sima"))
        # ESPN disabled: matches() reads the stored catalogue (empty)
        # instead of touching the network.
        server.espn_enabled = lambda: False
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        server.PRIMARY_STORE = cls._store
        server.CANONICAL_DB = cls._canonical
        server.espn_enabled = cls._espn_enabled
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls._folder.cleanup()

    def setUp(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()

    def _get(self, path):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}{path}", timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_slug_form_returns_profile(self):
        # On the pre-fix code this returned 404 — the exact live symptom.
        status, body = self._get("/api/players/profile?player=abdallah-sima")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("player"), "Abdallah Sima")
        self.assertEqual(body.get("team"), "Lens")
        self.assertEqual(body["totals"]["goals"], 1)
        self.assertEqual(body["totals"]["appearances"], 1)

    def test_display_name_still_works(self):
        status, body = self._get("/api/players/profile?player=Abdallah%20Sima")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("player"), "Abdallah Sima")

    def test_slug_with_wrong_team_still_404(self):
        status, body = self._get(
            "/api/players/profile?player=abdallah-sima&team=Paris")
        self.assertEqual(status, 404)
        self.assertIn("error", body)

    def test_unknown_slug_still_404(self):
        status, body = self._get("/api/players/profile?player=no-such-player")
        self.assertEqual(status, 404)
        self.assertIn("error", body)


if __name__ == "__main__":
    unittest.main()
