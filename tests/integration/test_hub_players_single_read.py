"""The /api/hub/players team_id filter must answer from ONE unpaged
catalogue read (audit cycle 245).

Live symptom 2026-12-06: /api/hub/players?team_id=team:bayern-munich
did not answer within a 90s curl timeout (HTTP 000, empty body) —
the smoke recorded total 0 for Bayern and total None for Bournemouth
(the largest catalogue team). Root cause: GlobalDataHub._all_entities
paged the whole player catalogue through search_entities (100
rows/page) — 31 fresh Supabase pooler connections (~3s of
TCP+TLS+SCRAM each) — plus a paged search whose page the team branch
discarded. The fix (services/api/global_hub.py): _all_entities reads
the catalogue once via list_all_entities (one connection, same rows
in the same order, query filter applied in Python), and the
team-only search resolves the team first and skips the wasted paged
read entirely when it resolves.
"""
import sys
import tempfile
import unittest
import urllib.request  # noqa: F401  (pre-loads http.client before the
# services/api sys.path insert below — services/api/http shadows the
# stdlib http package, the same convention as test_hub_team_filter)
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "api"))

from services.api.global_hub import GlobalDataHub  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402


class HubPlayersSingleReadTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.canonical_path = Path(self._folder.name) / "canonical.db"
        self.canonical = CanonicalStore(self.canonical_path)
        self.canonical.ensure_entity(
            "team", "Bayern Munich", {"source": "thesportsdb"},
            entity_id="team:bayern-munich")
        for i in range(350):
            self.canonical.ensure_entity(
                "player", f"Aaa Filler {i:03d}",
                {"team": "Filler FC", "position": "Midfielder",
                 "source": "thesportsdb"},
                entity_id=f"player:filler:{i:03d}")
        for j, name in enumerate(("Jamal Musiala", "Harry Kane",
                                  "Kylian Mbappé")):
            self.canonical.ensure_entity(
                "player", name,
                {"team": "Bayern Munich", "position": "Forward",
                 "source": "thesportsdb"},
                entity_id=f"player:thesportsdb:99{j}")

    def tearDown(self):
        self._folder.cleanup()

    def test_team_filter_opens_few_connections_at_scale(self):
        # 353 players needed 4 page connections under the old loop
        # (plus the paged search and the sqlite init open); the
        # single unpaged read needs exactly 1 read connection.
        # Counted opens: 1 CanonicalStore.__init__ schema open +
        # 1 get_entity (team resolution) + 1 search_transfer_player_ids
        # + 1 list_all_entities. On postgres the init is a
        # once-per-process guarded DDL pass, not a per-request open,
        # so the live call pays 3 connections, not 31+.
        orig_connect = CanonicalStore._connect
        calls = []

        @contextmanager
        def counting_connect(self):
            calls.append(1)
            with orig_connect(self) as db:
                yield db

        with mock.patch.object(CanonicalStore, "_connect",
                               counting_connect):
            result = GlobalDataHub(self.canonical_path).search(
                "player", team_id="team:bayern-munich", limit=1)
        self.assertEqual(len(calls), 4)
        self.assertEqual(result["total"], 3)
        self.assertEqual(
            [item["display_name"] for item in result["items"]],
            ["Harry Kane"])

    def test_team_filter_query_applies_in_python(self):
        # The query filter _all_entities used to get from
        # search_entities (ILIKE %q%, accent fallback on zero hits)
        # now runs in Python over the single read — exact substring,
        # and the folded fallback ('Mbappe' finds 'Mbappé').
        hub = GlobalDataHub(self.canonical_path)
        exact = hub.search("player", query="Kane",
                           team_id="team:bayern-munich", limit=10)
        self.assertEqual(exact["total"], 1)
        self.assertEqual(exact["items"][0]["display_name"], "Harry Kane")
        folded = hub.search("player", query="Mbappe",
                            team_id="team:bayern-munich", limit=10)
        self.assertEqual(folded["total"], 1)
        self.assertEqual(folded["items"][0]["display_name"],
                         "Kylian Mbappé")
        missing = hub.search("player", query="Zzznope",
                             team_id="team:bayern-munich", limit=10)
        self.assertEqual(missing["total"], 0)


if __name__ == "__main__":
    unittest.main()
