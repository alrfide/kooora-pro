"""build_team_hub must answer from TWO connections total (audit cycle 248).

Live symptom 2026-12-06: /api/teams/arsenal/hub answered in ~21s
(measured 20.6s; wolfsburg 105.9s before the cycle-245 fix, then
~21s after it). Root cause: every step of the hub build opened its
own fresh connection -- find_team, _club_variants and the
matches/events query on the primary store, plus source_records for
lineups, list_all_entities for the roster and get_entity per variant
for metadata on the canonical store -- and each fresh psycopg
connection to the Supabase pooler costs ~3s of TCP+TLS+SCRAM (the
same disease cycles 245/247 fixed in the catalogue read, the
hub-players filter, scouting profiles and the league seeding). The
fix: build_team_hub shares ONE primary connection across resolve +
variants + matches + events, and CanonicalStore.team_hub_snapshot
reads players + teams (+ sources provenance) + lineups in ONE
canonical connection; the helpers accept the pre-read rows. Same
queries, same rows, same order, same filters -- only the connection
count changes.
"""
import os
import sys
import tempfile
import unittest
import urllib.request  # noqa: F401  (pre-loads http.client before the
# services/api sys.path insert below -- services/api/http shadows the
# stdlib http package, the same convention as test_hub_players_single_read)
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('DATABASE_PATH', str(Path('/tmp') / 'kooora-hub1c-shared.db'))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(Path('/tmp') / 'kooora-hub1c-shared-canonical.db'))
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'services' / 'api'))

import server  # noqa: E402
from services.api.persistence import CanonicalStore  # noqa: E402
from services.api.team_hub import _team_metadata, build_team_hub  # noqa: E402


def _match(mid, home, away, hs, as_, kickoff, league='Serie A'):
    return {'id': mid, 'home': home, 'away': away, 'home_score': hs,
            'away_score': as_, 'status': 'FT', 'minute': 90,
            'kickoff': kickoff, 'league': league, 'country': 'Italy',
            'source': 'espn', 'demo': False, 'events': []}


class TeamHubSingleConnectionTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.primary_path = Path(self._folder.name) / 'primary.db'
        self.canonical_path = Path(self._folder.name) / 'canonical.db'
        from services.api.db import PrimaryStore
        self.store = PrimaryStore(self.primary_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            # One club, two stored identities: domestic + UEFA spelling.
            server.save_match(c, _match('espn-dom-1', 'Inter', 'Torino', 2, 0,
                                        '2026-11-21T19:45:00Z'), 'espn')
            server.save_match(c, _match('espn-ucl-1', 'Internazionale', 'Ajax Amsterdam',
                                        1, 1, '2026-11-25T20:00:00Z',
                                        league='UEFA Champions League'), 'espn')
            # Goal event filed under the UEFA spelling.
            c.execute("INSERT INTO events VALUES('ev-ucl-1','espn-ucl-1',44,'goal','Goal','Internazionale','L. Martinez','espn')")
        canonical = CanonicalStore(self.canonical_path)
        canonical.ensure_entity(
            'team', 'Inter',
            {'venue': 'San Siro', 'venue_location': 'Milan, Italy',
             'formed_year': 1908, 'badge': 'https://example.invalid/inter.png',
             'aliases': ['Internazionale'], 'source': 'thesportsdb'},
            entity_id='team:inter')
        canonical.record_source(
            'thesportsdb', 'team', '133604',
            {'team': 'Inter', 'venue': 'San Siro'},
            canonical_entity_id='team:inter')
        canonical.record_source('espn', 'lineup', 'espn-ucl-1:internazionale',
                                {'team': 'Internazionale', 'fixture_id': 'espn-ucl-1',
                                 'players': [{'name': 'L. Martinez', 'starter': True, 'position': 'Forward', 'number': 10},
                                             {'name': 'N. Barella', 'starter': True, 'position': 'Midfielder', 'number': 23}]})
        canonical.record_source('espn', 'lineup', 'espn-dom-1:inter',
                                {'team': 'Inter', 'fixture_id': 'espn-dom-1',
                                 'players': [{'name': 'L. Martinez', 'starter': True, 'position': 'Forward', 'number': 10}]})
        canonical.ensure_entity(
            'player', 'H. Calhanoglu',
            {'team': 'Internazionale', 'position': 'Midfielder',
             'nationality': 'Türkiye', 'source': 'thesportsdb'},
            entity_id='player:thesportsdb:999')
        self.canonical = canonical

    def tearDown(self):
        self._folder.cleanup()

    def test_build_team_hub_opens_two_connections(self):
        # Before the fix the hub paid 3 primary opens (find_team +
        # _club_variants + matches/events) and 3 canonical opens
        # (lineups + roster + metadata); now it pays 1 + 1.
        # Counted canonical opens: 1 CanonicalStore.__init__ schema
        # open + 1 team_hub_snapshot read. On postgres the init is a
        # once-per-process guarded DDL pass, not a per-request open,
        # so the live hub pays 1 canonical connection, not 3.
        orig_primary = self.store.connect
        primary_calls = []

        @contextmanager
        def counting_primary():
            primary_calls.append(1)
            with orig_primary() as c:
                yield c

        orig_connect = CanonicalStore._connect
        canonical_calls = []

        @contextmanager
        def counting_connect(self):
            canonical_calls.append(1)
            with orig_connect(self) as db:
                yield db

        with mock.patch.object(CanonicalStore, '_connect',
                               counting_connect):
            hub = build_team_hub(counting_primary, self.canonical_path,
                                 'team:inter')
        self.assertEqual(len(primary_calls), 1)
        self.assertEqual(len(canonical_calls), 2)
        self.assertIsNotNone(hub)
        self.assertEqual(sorted(p['name'] for p in hub['squad']),
                         ['H. Calhanoglu', 'L. Martinez', 'N. Barella'])
        self.assertEqual(hub['stats']['played'], 2)
        self.assertEqual(hub['top_scorers'],
                         [{'player': 'L. Martinez', 'goals': 1}])
        self.assertEqual(hub['team']['metadata']['venue'], 'San Siro')
        self.assertEqual(hub['team']['metadata']['venue_location'],
                         'Milan, Italy')

    def test_snapshot_matches_the_separate_reads(self):
        players, teams, lineups = self.canonical.team_hub_snapshot()
        self.assertEqual(players,
                         self.canonical.list_all_entities('player'))
        by_id = lambda rows: sorted(rows, key=lambda r: r['external_id'])
        self.assertEqual(by_id(lineups),
                         by_id(self.canonical.source_records('espn', 'lineup')))
        got = self.canonical.get_entity('team', 'team:inter')
        snap_team = next(t for t in teams if t['id'] == 'team:inter')
        for key in ('id', 'display_name', 'attributes', 'sources'):
            self.assertEqual(snap_team[key], got[key])
        # The metadata helper answers identically from the snapshot.
        self.assertEqual(
            _team_metadata(self.canonical_path, 'team:inter', teams=teams),
            _team_metadata(self.canonical_path, 'team:inter'))


if __name__ == '__main__':
    unittest.main()
