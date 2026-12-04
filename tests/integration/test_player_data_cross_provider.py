"""Integration: sync_player_data must enrich finished matches whose
canonical id came from another provider first.

Root cause (verified live 2026-12-04, audit cycle 150): every recent
Bundesliga domestic match is stored first by OpenLigaDB (the boot
pass runs OpenLigaDB before ESPN), so the ESPN merge keeps the
``openligadb-*`` id and records the ESPN id only in
``payload['sources']['espn']``. But sync_player_data selected only
``WHERE id LIKE 'espn-%'``, so no Bundesliga domestic match was ever
enriched with its ESPN summary — and 11 of 18 Bundesliga clubs
(Frankfurt, Werder, Wolfsburg, Gladbach, Mainz, Köln, Augsburg,
Heidenheim, St. Pauli, Bochum, Hamburg) showed an empty squad with
" No stored squad data for this club yet." although each has ~147
stored finished matches. Only clubs that played a European match
(espn-* id) in the last days had a lineup-derived squad. The fix
resolves the ESPN event id from ``sources['espn']`` for any finished
match, so the cycle-102 promise ("the next sync_player_data restores
every club that played within the last week") holds for Bundesliga
too. Matches with no ESPN source at all (football.json archive) are
still skipped, never attempted.
"""
import json
import sys
import tempfile
import unittest
import urllib.error  # noqa: F401  (import before the path tweak: stdlib http
import urllib.request  # noqa: F401  must win over services/api/http/)
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "services" / "api"))
sys.path.append(str(ROOT / "services" / "workers"))

from services.api import db as primary_db  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402
from services.api.sync.multi_provider import upsert_records  # noqa: E402
import server  # noqa: E402
import sync_player_data  # noqa: E402  (services/workers, on sys.path via ROOT)


def _bundesliga_summary():
    return {
        "events": [],
        "lineups": [
            {"team": "VfB Stuttgart",
             "players": [{"name": "S. Guirassy", "starter": True},
                         {"name": "C. Führich", "starter": True}]},
            {"team": "Eintracht Frankfurt",
             "players": [{"name": "O. Marmoush", "starter": True},
                         {"name": "H. Ekitike", "starter": True}]},
        ],
        "statistics": [],
    }


def _premier_summary():
    return {
        "events": [],
        "lineups": [
            {"team": "Arsenal",
             "players": [{"name": "B. Saka", "starter": True}]},
            {"team": "Chelsea",
             "players": [{"name": "C. Palmer", "starter": True}]},
        ],
        "statistics": [],
    }


class CrossProviderEnrichmentTests(unittest.TestCase):
    """Drive the real worker against a store with a merged match."""

    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.database = str(Path(self._folder.name) / "primary.db")
        self.canonical = str(Path(self._folder.name) / "canonical.db")
        self._orig_store = server.PRIMARY_STORE
        server.PRIMARY_STORE = primary_db.PrimaryStore(self.database)
        server.init_db()
        # Bundesliga match stored FIRST by OpenLigaDB, then merged with
        # ESPN (the real boot order): canonical id stays openligadb-*,
        # the ESPN id survives only in payload['sources']['espn'].
        with server.connect() as c:
            upsert_records(server.connect, server.save_match, [
                {"id": "openligadb-83247", "league": "Bundesliga",
                 "country": "Germany", "home": "VfB Stuttgart",
                 "away": "Eintracht Frankfurt", "home_score": 2,
                 "away_score": 1, "status": "FT", "minute": 90,
                 "kickoff": "2026-11-28T17:30:00Z", "source": "openligadb",
                 "demo": False, "events": []},
            ], "openligadb")
            upsert_records(server.connect, server.save_match, [
                {"id": "espn-401884000", "league": "Bundesliga",
                 "country": "Germany", "home": "VfB Stuttgart",
                 "away": "Eintracht Frankfurt", "home_score": 2,
                 "away_score": 1, "status": "FT", "minute": 90,
                 "kickoff": "2026-11-28T17:30:00Z", "source": "espn",
                 "demo": False, "events": []},
            ], "espn")
            # Plain espn-* control match.
            upsert_records(server.connect, server.save_match, [
                {"id": "espn-401880001", "league": "Premier League",
                 "country": "England", "home": "Arsenal",
                 "away": "Chelsea", "home_score": 1, "away_score": 0,
                 "status": "FT", "minute": 90,
                 "kickoff": "2026-12-02T20:00:00Z", "source": "espn",
                 "demo": False, "events": []},
            ], "espn")
            # football.json archive match: no ESPN source at all.
            upsert_records(server.connect, server.save_match, [
                {"id": "football-2021-001", "league": "Bundesliga",
                 "country": "Germany", "home": "VfB Stuttgart",
                 "away": "Eintracht Frankfurt", "home_score": 0,
                 "away_score": 0, "status": "FT", "minute": 90,
                 "kickoff": "2021-08-14T13:30:00Z", "source": "football-json",
                 "demo": False, "events": []},
            ], "football-json")
        self.calls = []

        def fake_fetch(slug, event_id):
            self.calls.append((slug, event_id))
            return {"_sentinel": True}

        def fake_parse(payload, slug, event_id):
            if event_id == "401884000":
                return _bundesliga_summary()
            if event_id == "401880001":
                return _premier_summary()
            raise AssertionError(f"unexpected event id {event_id!r}")

        self._fetch = mock.patch.object(
            sync_player_data.espn, "fetch_summary", fake_fetch)
        self._parse = mock.patch.object(
            sync_player_data.espn, "parse_summary", fake_parse)
        self._fetch.start()
        self._parse.start()

    def tearDown(self):
        self._fetch.stop()
        self._parse.stop()
        server.PRIMARY_STORE = self._orig_store
        self._folder.cleanup()

    def _run_worker(self):
        with mock.patch.object(sys, "argv", [
                "sync_player_data.py", "--database", self.database,
                "--canonical", self.canonical]):
            return sync_player_data.main()

    def _lineup_fixtures(self):
        store = CanonicalStore(Path(self.canonical))
        return {str(r["payload"].get("fixture_id"))
                for r in store.source_records("espn", "lineup")}

    def test_merged_openligadb_match_is_enriched_from_espn_source(self):
        self.assertEqual(self._run_worker(), 0)
        # The ESPN event id came from payload['sources']['espn'],
        # not from the canonical (openligadb-*) id.
        self.assertIn(("ger.1", "401884000"), self.calls)
        self.assertIn(("eng.1", "401880001"), self.calls)
        fixtures = self._lineup_fixtures()
        self.assertIn("openligadb-83247", fixtures)
        self.assertIn("espn-401880001", fixtures)
        # The archive match has no ESPN source: never attempted.
        self.assertEqual({eid for _slug, eid in self.calls},
                         {"401884000", "401880001"})

    def test_second_run_is_a_noop(self):
        self.assertEqual(self._run_worker(), 0)
        self.calls.clear()
        self.assertEqual(self._run_worker(), 0)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
