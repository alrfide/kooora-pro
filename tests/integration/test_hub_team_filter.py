"""The /api/hub/players team_id filter must filter by the player's
canonical team, not only by reviewed transfer records (audit cycle 119).

Live symptom found 2026-12-03 by rotation, documented as out of
scope in cycle 118: /api/hub/players?team_id=team:bayern-munich
returned total 0 although the canonical store holds Bayern players
— the filter only matched hub_transfers rows, and there are no
reviewed transfers live. The fix (services/api/global_hub.py):
resolve team_id to canonical team keys (stored id, display name,
alias, or the cycle-103 short-form subset rule, unique key only)
and match players on team_key(attributes.team), keeping reviewed
transfer records as a union, not a replacement. When team_id is
combined with a resolvable league_id the two filters intersect
(the team must play in that league); an unresolvable team_id keeps
the old transfer-only behaviour, so it is honestly empty instead
of silently unfiltered.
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
from services.api.global_hub import GlobalDataHub  # noqa: E402

GER_TEAMS = ["Borussia Dortmund", "Bayern Munich",
             "Bayer Leverkusen", "RB Leipzig"]
ENG_TEAMS = ["Arsenal", "Chelsea", "Liverpool", "Manchester City"]
ITA_TEAMS = ["Inter", "AC Milan", "Juventus", "Napoli"]
BRA_TEAMS = ["Flamengo", "Palmeiras"]
SCORES = [(2, 1), (1, 1), (3, 0), (0, 2), (1, 0)]

# Canonical teams: the cycle-118 set plus Borussia Dortmund (needed so
# a league+team intersection test can tell "all Bundesliga players"
# from "Bayern players only").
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
    ("player:test-brandt", "Julian Brandt", "Borussia Dortmund"),
    ("player:test-lautaro", "Lautaro Martinez", "Inter"),
    ("player:test-bellingham", "Jude Bellingham", "Real Madrid"),
    # A player with no team attribute at all: team_key(None) must
    # never match any team filter.
    ("player:test-free", "Free Agent", None),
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
                "id": f"ht-{tag}-{i:02d}", "league": league,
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
        database = str(Path(cls._folder.name) / "hub-team.db")
        canonical = str(Path(cls._folder.name) / "canonical.db")
        cls.store = primary_db.PrimaryStore(database)
        with cls.store.connect() as connection:
            connection.executescript(cls.store.schema_sql())
            for fixture in _seed_matches():
                server.save_match(connection, fixture, "espn")
        server.PRIMARY_STORE = cls.store
        server.CANONICAL_DB = Path(canonical)
        cls.canonical_path = Path(canonical)
        from services.api.persistence import CanonicalStore
        canonical_store = CanonicalStore(canonical)
        for entity_id, name, attrs in CANONICAL_TEAMS:
            canonical_store.ensure_entity(
                "team", name, dict(attrs, source="thesportsdb"),
                entity_id=entity_id)
        for entity_id, name, team in CANONICAL_PLAYERS:
            attrs = {"position": "Forward", "source": "thesportsdb"}
            if team is not None:
                attrs["team"] = team
            canonical_store.ensure_entity(
                "player", name, attrs, entity_id=entity_id)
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


class HubTeamPlayersTests(_Base):
    def test_players_team_canonical_id_filters(self):
        # On the pre-fix code this returned total 0 — the filter only
        # matched reviewed transfer records, of which there are none.
        status, body = self._get(
            "/api/hub/players?team_id=team:bayern-munich&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-musiala"])
        self.assertEqual(body["total"], 1)

    def test_players_team_spelling_variant_matches(self):
        # The player's stored team is 'Inter'; the canonical team is
        # 'Internazionale' with alias 'Inter' — the identity-aware
        # key match must resolve it, as the club hub does.
        status, body = self._get(
            "/api/hub/players?team_id=team:internazionale&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-lautaro"])
        self.assertEqual(body["total"], 1)

    def test_players_team_display_name_filters(self):
        status, body = self._get(
            "/api/hub/players?team_id=Bayern%20Munich&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-musiala"])
        self.assertEqual(body["total"], 1)

    def test_players_team_short_form_filters(self):
        # Cycle-103 subset rule: 'bayern' is a strict subset of the
        # tokens of exactly one canonical club.
        status, body = self._get(
            "/api/hub/players?team_id=bayern&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-musiala"])
        self.assertEqual(body["total"], 1)

    def test_players_team_no_stored_match_still_filters(self):
        # Real Madrid plays no seeded match, so no match-derived link
        # exists — the derivation is from the canonical team
        # attribute, not from stored matches.
        status, body = self._get(
            "/api/hub/players?team_id=team:real-madrid&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-bellingham"])
        self.assertEqual(body["total"], 1)

    def test_players_team_unresolvable_returns_empty(self):
        # No new error mode, but no silent unfiltered dump either:
        # an unknown team keeps the old transfer-only behaviour,
        # which matches nothing here.
        status, body = self._get(
            "/api/hub/players?team_id=xyz&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 0)
        self.assertEqual(body["items"], [])

    def test_players_team_and_league_intersect(self):
        # On the pre-fix code this returned BOTH Bundesliga players —
        # team_id only added transfer matches (none), so the league
        # filter answered alone.
        status, body = self._get(
            "/api/hub/players?league_id=ger.1"
            "&team_id=team:bayern-munich&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-musiala"])
        self.assertEqual(body["total"], 1)

    def test_players_team_and_league_mismatch_empty(self):
        # Bayern plays no Premier League match: the intersection is
        # honestly empty, not the whole league.
        status, body = self._get(
            "/api/hub/players?league_id=eng.1"
            "&team_id=team:bayern-munich&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 0)
        self.assertEqual(body["items"], [])

    def test_players_team_pagination_total_is_honest(self):
        status, body = self._get(
            "/api/hub/players?team_id=team:borussia-dortmund"
            "&limit=1&offset=0")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 1)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["id"], "player:test-brandt")

    def test_players_no_filter_unchanged(self):
        status, body = self._get("/api/hub/players?limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 7)


class HubTeamTransferUnionTests(_Base):
    """Reviewed transfer records stay a union, not a replacement:
    a player whose canonical team is elsewhere but who has a
    reviewed transfer involving the filtered team still matches."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The transfer is a Premier League transfer (league-scoped),
        # so the league branch can match it only when the league
        # filter resolves to the same stored league id.
        from services.api.persistence import CanonicalStore
        CanonicalStore(cls.canonical_path).ensure_entity(
            "league", "Premier League",
            {"country": "England", "source": "stored-catalogue"},
            entity_id="league:premier-league")
        GlobalDataHub(cls.canonical_path).record_transfer({
            "player_id": "player:test-saka",
            "source": "test-fixture", "source_reference": "saka-bayern-1",
            "effective_date": "2026-11-15",
            "from_team_id": "team:arsenal",
            "to_team_id": "team:bayern-munich",
            "league_id": "league:premier-league",
            "transfer_type": "permanent"})

    def test_players_team_union_includes_transfer_record(self):
        # Saka's canonical team is still Arsenal, but his reviewed
        # transfer to Bayern keeps him in the Bayern filter.
        status, body = self._get(
            "/api/hub/players?team_id=team:bayern-munich&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(sorted(x["id"] for x in body["items"]), [
            "player:test-musiala", "player:test-saka"])
        self.assertEqual(body["total"], 2)

    def test_players_team_union_pagination_total_is_honest(self):
        # The filter must page the whole catalogue before slicing,
        # or `total` would describe one window, not the team.
        status, body = self._get(
            "/api/hub/players?team_id=team:bayern-munich"
            "&limit=1&offset=1")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 2)
        self.assertEqual(len(body["items"]), 1)

    def test_players_team_and_league_transfer_still_scoped(self):
        # The transfer union does not escape the league filter:
        # Saka's transfer is to Bayern, but his stored team plays
        # in the Premier League, so ger.1 + Bayern still excludes
        # him while eng.1 + Bayern includes him via the record.
        status, body = self._get(
            "/api/hub/players?league_id=ger.1"
            "&team_id=team:bayern-munich&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-musiala"])
        self.assertEqual(body["total"], 1)
        status, body = self._get(
            "/api/hub/players?league_id=eng.1"
            "&team_id=team:bayern-munich&limit=50")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in body["items"]],
                         ["player:test-saka"])
        self.assertEqual(body["total"], 1)


if __name__ == "__main__":
    unittest.main()
