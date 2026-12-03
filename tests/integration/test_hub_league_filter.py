"""The /api/hub/* league filter must filter by the league, not ignore
it or return nothing (audit cycle 118).

Live symptoms found 2026-12-03 by rotation, documented as out of
scope in cycle 115 (tests/integration/test_predictions_elo_league_
alias.py): the hub names the same `league_id` filter the rest of the
API honours, but

* /api/hub/players?league_id=eng.1 returned total 0 although the
  store holds Premier League players — the filter only matched
  reviewed transfer records (hub_transfers.league_id), and there are
  none live;
* /api/hub/teams?league_id=eng.1 returned ALL teams, filter silently
  ignored — Bayer Leverkusen (Bundesliga) answered a Premier League
  query;
* /api/hub/leagues returned total 0 — the canonical store holds no
  league entities at all.

The fix (services/api/global_hub.py): team-to-league links are
derived from stored matches — the primary store's matches table
carries league_id plus home/away team ids, the same real data the
club hubs already read. The league value resolves through
espn_provider.resolve_league exactly like server._stored_league_id
(slug, display name and stored id all land on the same stored rows;
unresolvable values keep the old exact comparison and match
nothing). Canonical league entities are seeded lazily from the
primary leagues table when /api/hub/leagues is listed, so the
directory's third kind stops being empty. `league` is an alias for
`league_id` on the hub search endpoint, the same convention cycles
113/114/115 established elsewhere (league wins when both are
present).
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api import db as primary_db  # noqa: E402
import server  # noqa: E402

GER_TEAMS = ["Borussia Dortmund", "Bayern Munich",
             "Bayer Leverkusen", "RB Leipzig"]
ENG_TEAMS = ["Arsenal", "Chelsea", "Liverpool", "Manchester City"]
ITA_TEAMS = ["Inter", "AC Milan", "Juventus", "Napoli"]
BRA_TEAMS = ["Flamengo", "Palmeiras"]
SCORES = [(2, 1), (1, 1), (3, 0), (0, 2), (1, 0)]

# Canonical teams: a subset of the primary-store clubs, deliberately
# including the Inter/Internazionale spelling split (cycle 103) and a
# club with no stored match in any seeded league (Real Madrid).
CANONICAL_TEAMS = [
    ("team:arsenal", "Arsenal", {}),
    ("team:chelsea", "Chelsea", {}),
    ("team:bayern-munich", "Bayern Munich", {}),
    ("team:borussia-dortmund", "Borussia Dortmund", {}),
    ("team:bayer-leverkusen", "Bayer Leverkusen",
     {"aliases": ["Bayer", "Bayer 04 Leverkusen"]}),
    ("team:internazionale", "Internazionale",
     {"aliases": ["Inter", "Inter Milan"]}),
    ("team:real-madrid", "Real Madrid", {}),
]

CANONICAL_PLAYERS = [
    ("player:test-saka", "Bukayo Saka", "Arsenal"),
    ("player:test-salah", "Mohamed Salah", "Liverpool"),
    ("player:test-musiala", "Jamal Musiala", "Bayern Munich"),
    ("player:test-lautaro", "Lautaro Martinez", "Inter"),
    ("player:test-bellingham", "Jude Bellingham", "Real Madrid"),
]


def _seed_matches():
    """12 finished matches per league, round-robin so every team plays."""
    base = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    fixtures = []
    for league, teams, tag, country, hour in (
            ("Bundesliga", GER_TEAMS, "ger", "Germany", 12),
            ("Premier League", ENG_TEAMS, "eng", "England", 15),
            ("Serie A", ITA_TEAMS, "ita", "Italy", 18),
            ("Brasileirão Série A", BRA_TEAMS, "bra", "Brazil", 21)):
        for i in range(12):
            home, away = teams[i % len(teams)], teams[(i + 1) % len(teams)]
            hs, aws = SCORES[i % len(SCORES)]
            fixtures.append({
                "id": f"hl-{tag}-{i:02d}", "league": league,
                "country": country, "home": home, "away": away,
                "home_score": hs, "away_score": aws, "status": "FT",
                "minute": 90,
                "kickoff": (base + timedelta(days=i, hours=hour - 12)
                            ).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "source": "espn", "demo": False, "events": []})
    return fixtures


class _Base(unittest.TestCase):
    """Isolated stores + live HTTP server, per the cycle-113 pattern."""

    @classmethod
    def setUpClass(cls):
        cls._store = server.PRIMARY_STORE
        cls._canonical = server.CANONICAL_DB
        cls._folder = tempfile.TemporaryDirectory()
        database = str(Path(cls._folder.name) / "hub-league.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in _seed_matches():
                server.save_match(connection, fixture, "espn")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        from services.api.persistence import CanonicalStore
        canonical_store = CanonicalStore(canonical)
        for entity_id, name, attrs in CANONICAL_TEAMS:
            canonical_store.ensure_entity(
                "team", name, dict(attrs, source="thesportsdb"),
                entity_id=entity_id)
        for entity_id, name, team in CANONICAL_PLAYERS:
            canonical_store.ensure_entity(
                "player", name,
                {"team": team, "position": "Forward",
                 "source": "thesportsdb"},
                entity_id=entity_id)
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
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()
        cls._folder.cleanup()

    def setUp(self):
        server.APP_CACHE._local.clear()
        server.RESPONSE_CACHE.invalidate_all()

    def _get(self, path):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}{path}",
                    timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))


class HubLeagueTeamsTests(_Base):
    def test_teams_league_slug_filters(self):
        # On the pre-fix code this returned all 7 canonical teams —
        # the filter was silently ignored.
        status, body = self._get("/api/hub/teams?league_id=ger.1&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(sorted(x["id"] for x in body["items"]), [
            "team:bayer-leverkusen", "team:bayern-munich",
            "team:borussia-dortmund"])
        self.assertEqual(body["total"], 3)

    def test_teams_league_other_slug(self):
        status, body = self._get("/api/hub/teams?league_id=eng.1&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(sorted(x["id"] for x in body["items"]), [
            "team:arsenal", "team:chelsea"])
        self.assertEqual(body["total"], 2)

    def test_teams_league_spelling_variant_matches(self):
        # Canonical 'Internazionale' (alias 'Inter') plays in Serie A
        # under the primary spelling 'Inter' — the identity-aware
        # key match must resolve it, as the club hub does.
        status, body = self._get("/api/hub/teams?league_id=ita.1&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["team:internazionale"])
        self.assertEqual(body["total"], 1)

    def test_teams_league_stored_id_form(self):
        status, body = self._get(
            "/api/hub/teams?league_id=league:bundesliga&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 3)

    def test_teams_league_display_name(self):
        status, body = self._get(
            "/api/hub/teams?league_id=Bundesliga&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 3)

    def test_teams_league_alias_parameter(self):
        # `league` is an alias for `league_id` (cycles 113/114/115).
        status, body = self._get("/api/hub/teams?league=ger.1&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 3)

    def test_teams_league_wins_when_both_present(self):
        status, body = self._get(
            "/api/hub/teams?league=eng.1&league_id=ger.1&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 2)

    def test_teams_unresolvable_league_returns_empty(self):
        # No new error mode, but no silent unfiltered dump either:
        # an unknown league matches no stored match, so total is 0.
        status, body = self._get("/api/hub/teams?league_id=xyz&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 0)
        self.assertEqual(body["items"], [])

    def test_teams_no_filter_unchanged(self):
        status, body = self._get("/api/hub/teams?limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 7)


class HubLeaguePlayersTests(_Base):
    def test_players_league_slug_filters(self):
        # On the pre-fix code this returned total 0 — the filter only
        # matched reviewed transfer records, of which there are none.
        status, body = self._get("/api/hub/players?league_id=eng.1&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(sorted(x["id"] for x in body["items"]), [
            "player:test-saka", "player:test-salah"])
        self.assertEqual(body["total"], 2)

    def test_players_league_variant_spelling(self):
        # The player's stored team is 'Inter'; the league's stored
        # matches use the same spelling, so the key match holds.
        status, body = self._get("/api/hub/players?league_id=ita.1&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-lautaro"])
        self.assertEqual(body["total"], 1)

    def test_players_league_stored_id_form(self):
        status, body = self._get(
            "/api/hub/players?league_id=league:bundesliga&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-musiala"])
        self.assertEqual(body["total"], 1)

    def test_players_unresolvable_league_returns_empty(self):
        status, body = self._get("/api/hub/players?league_id=xyz&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 0)
        self.assertEqual(body["items"], [])

    def test_players_no_filter_unchanged(self):
        status, body = self._get("/api/hub/players?limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 5)

    def test_players_league_pagination_total_is_honest(self):
        # The filter must page the whole catalogue before slicing,
        # or `total` would describe one 100-row window, not the league.
        status, body = self._get(
            "/api/hub/players?league_id=eng.1&limit=1&offset=1")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 2)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["id"], "player:test-salah")


class HubLeagueListTests(_Base):
    def test_leagues_list_seeded_from_catalogue(self):
        # On the pre-fix code this returned total 0 — no canonical
        # league entities existed at all.
        status, body = self._get("/api/hub/leagues?limit=50")
        self.assertEqual(status, 200)
        ids = sorted(x["id"] for x in body["items"])
        self.assertIn("league:bundesliga", ids)
        self.assertIn("league:premier-league", ids)
        self.assertIn("league:serie-a", ids)
        self.assertIn("league:brasileirão-série-a", ids)
        self.assertEqual(body["total"], 4)

    def test_league_profile_resolves_after_seeding(self):
        self._get("/api/hub/leagues?limit=50")
        status, body = self._get("/api/hub/leagues/league:bundesliga")
        self.assertEqual(status, 200)
        self.assertEqual(body["item"]["display_name"], "Bundesliga")


class HubCatalogInteractionTests(_Base):
    """Seeding canonical leagues changes the catalogue's provenance
    label, not its answers (audit cycle 118 follow-up).

    The cycle-83 smoke check pinned kind=='match-catalog' for
    /api/catalog/leagues?q=Brasileirao as proof the accent-folded
    scan ran. Once /api/hub/leagues seeds canonical league entities
    from the primary leagues table, the catalogue finds the league
    in canonical first (which also folds accents, cycle 81) and the
    match-catalog supplement is deduped by id — so the kind becomes
    'canonical'. The league must still be found, and its profile
    must resolve as imported-canonical. Pin both, so a future cycle
    does not chase the kind flip as a regression.
    """

    def test_catalog_still_finds_brasileirao_after_seeding(self):
        self._get("/api/hub/leagues?limit=50")
        status, body = self._get(
            "/api/catalog/leagues?q=Brasileirao&limit=10")
        self.assertEqual(status, 200)
        names = [(x["name"], x["kind"]) for x in body["items"]]
        self.assertIn(("Brasileirão Série A", "canonical"), names)

    def test_catalog_league_profile_is_canonical_after_seeding(self):
        self._get("/api/hub/leagues?limit=50")
        status, body = self._get(
            "/api/catalog/leagues/league%3Abrasileir%C3%A3o-s%C3%A9rie-a")
        self.assertEqual(status, 200)
        self.assertEqual(body["item"]["name"], "Brasileirão Série A")
        self.assertEqual(body["item"]["data_status"],
                         "imported-canonical")


if __name__ == "__main__":
    unittest.main()
