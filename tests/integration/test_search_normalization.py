"""Search normalization defects (audit list, fixed 2026-12-11).

- 'real-madrid' (hyphen) never matched 'Real Madrid'.
- 'debruyne' (missing space) never matched 'De Bruyne'.
- 'psg' abbreviation found nothing.
- 'salah' missed Mohamed Salah: canonical holding other Salahs
  suppressed the derived-lineup fallback entirely.
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

import server  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402
from services.api.textutil import fold_search, search_expansions, search_match  # noqa: E402


class FoldSearchTests(unittest.TestCase):
    def test_hyphen_and_space_equivalent(self):
        self.assertTrue(search_match("Real Madrid", "real-madrid"))
        self.assertTrue(search_match("Atlético-MG", "atletico mg"))

    def test_missing_space(self):
        self.assertTrue(search_match("Kevin De Bruyne", "debruyne"))
        self.assertTrue(search_match("Kevin DeBruyne", "de bruyne"))

    def test_no_false_positive(self):
        self.assertFalse(search_match("Real Madrid", "barcelona"))
        self.assertEqual(fold_search("  Paris   Saint-Germain "), "paris saint germain")

    def test_psg_expansion(self):
        self.assertEqual(search_expansions("psg"), ["paris saint germain"])
        self.assertEqual(search_expansions("arsenal"), [])


class StoreSearchTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.store = CanonicalStore(str(Path(self._folder.name) / "canonical.db"))
        self.store.create_entity("team", "Real Madrid", {}, entity_id="team:real-madrid")
        self.store.create_entity("team", "Paris Saint-Germain", {},
                                 entity_id="team:paris-saint-germain")
        self.store.create_entity("player", "Kevin De Bruyne", {},
                                 entity_id="player:kevin-de-bruyne")

    def tearDown(self):
        self._folder.cleanup()

    def test_hyphenated_query(self):
        items, total = self.store.search_entities("team", "real-madrid")
        self.assertEqual(total, 1)
        self.assertEqual(items[0]["display_name"], "Real Madrid")

    def test_missing_space_query(self):
        items, total = self.store.search_entities("player", "debruyne")
        self.assertEqual(total, 1)
        self.assertEqual(items[0]["display_name"], "Kevin De Bruyne")


class SearchEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from services.api import db as primary_db
        cls._canonical = server.CANONICAL_DB
        cls._store = server.PRIMARY_STORE
        cls._folder = tempfile.TemporaryDirectory()
        primary = primary_db.PrimaryStore(str(Path(cls._folder.name) / "primary.db"))
        with primary.connect() as connection:
            connection.executescript(primary.schema_sql())
        server.PRIMARY_STORE = primary
        canonical = str(Path(cls._folder.name) / "canonical.db")
        store = CanonicalStore(canonical)
        # Canonical holds a different Salah; Mohamed exists only in
        # stored lineups (the live defect shape).
        store.create_entity("player", "Ibrahim Salah", {}, entity_id="player:ibrahim-salah")
        store.create_entity("team", "Paris Saint-Germain", {},
                            entity_id="team:paris-saint-germain")
        store.record_source("espn", "lineup", "espn-1:liverpool", {
            "fixture_id": "espn-1", "team": "Liverpool",
            "players": [{"name": "Mohamed Salah", "position": "RW", "starter": True}]})
        server.CANONICAL_DB = Path(canonical)
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        server.CANONICAL_DB = cls._canonical
        server.PRIMARY_STORE = cls._store
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls._folder.cleanup()

    def _search(self, query):
        url = f"http://127.0.0.1:{self.port}/api/search?q={query}"
        with urllib.request.urlopen(url, timeout=15) as resp:
            return json.loads(resp.read())

    def test_salah_merges_derived_despite_canonical_hits(self):
        names = [i.get("name") for i in self._search("salah")["items"]]
        self.assertIn("Mohamed Salah", names)
        self.assertIn("Ibrahim Salah", names)

    def test_psg_abbreviation(self):
        names = [i.get("name") for i in self._search("psg")["items"]]
        self.assertIn("Paris Saint-Germain", names)


if __name__ == "__main__":
    unittest.main()
