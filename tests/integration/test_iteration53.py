"""Iteration 53: multi-provider layer, de-duplication, club hubs, ping.

Provider parsing tests run against REAL payloads recorded live on
2026-11-28 (tests/fixtures/openligadb_bl1.json,
thesportsdb_team_arsenal.json, thesportsdb_players_arsenal.json).
Dedup and hub tests use unique throwaway stores in the OS temp dir — they never
touch the shared suite databases.
"""
import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def tmp_db(name):
    """Unique, cross-platform throwaway DB path (no /tmp assumptions, no file locks)."""
    return Path(tempfile.gettempdir()) / f'kooora-iter53-{name}-{uuid.uuid4().hex}.db'

os.environ.setdefault('DATABASE_PATH', str(tmp_db('shared')))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(tmp_db('shared-canonical')))
sys.path.insert(0, str(ROOT)); sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.providers import identity, openligadb, thesportsdb
from services.api.providers.base import REGISTRY, providers_for
import server

FIXTURES = ROOT / 'tests' / 'fixtures'
def fixture(name): return json.loads((FIXTURES / name).read_text(encoding='utf-8'))

ESPN_BAYERN = {'id': 'espn-401000001', 'home': 'Bayern Munich', 'away': 'FC Cologne',
               'home_score': 1, 'away_score': 1, 'status': 'FT', 'minute': 90,
               'kickoff': '2026-11-20T19:30:00Z', 'league': 'Bundesliga',
               'country': 'Germany', 'source': 'espn', 'demo': False, 'events': []}


class IdentityTests(unittest.TestCase):
    def test_team_key_cross_provider_equivalence(self):
        self.assertEqual(identity.team_key('FC Bayern München'), identity.team_key('Bayern Munich'))
        self.assertEqual(identity.team_key('1. FC Köln'), identity.team_key('FC Cologne'))
        self.assertEqual(identity.team_key('SV Werder Bremen'), identity.team_key('Werder Bremen'))
        self.assertEqual(identity.team_key('Borussia Mönchengladbach'), identity.team_key('Borussia Monchengladbach'))
        self.assertEqual(identity.team_key('1. FSV Mainz 05'), identity.team_key('Mainz'))
        self.assertNotEqual(identity.team_key('Arsenal'), identity.team_key('Chelsea'))

    def test_match_key_espn_vs_openligadb(self):
        records = openligadb.parse_matches(fixture('openligadb_bl1.json'), 'bl1')
        bayern = next(r for r in records if 'Bayern' in r['home'])
        self.assertEqual(identity.match_key(bayern), identity.match_key(ESPN_BAYERN))
        self.assertTrue(identity.same_match(bayern, ESPN_BAYERN))

    def test_registry_domains(self):
        self.assertIn('espn', providers_for('live_scores'))
        self.assertIn('openligadb', providers_for('fixtures'))
        self.assertIn('thesportsdb', providers_for('team_metadata'))
        self.assertNotIn('thesportsdb', providers_for('live_scores'))


class OpenLigaDbParsingTests(unittest.TestCase):
    def test_finished_match_scores_and_goal_events(self):
        records = openligadb.parse_matches(fixture('openligadb_bl1.json'), 'bl1')
        self.assertEqual(len(records), 2)
        bayern = next(r for r in records if r['id'] == 'openligadb-83237')
        self.assertEqual((bayern['home'], bayern['away']), ('FC Bayern München', '1. FC Köln'))
        self.assertEqual((bayern['home_score'], bayern['away_score']), (1, 1))
        self.assertEqual(bayern['status'], 'FT')
        self.assertEqual(bayern['league'], 'Bundesliga')
        scorers = [(e['player'], e['team']) for e in bayern['events']]
        self.assertEqual(scorers, [('M. Moore', '1. FC Köln'), ('N. Brown', 'FC Bayern München')])

    def test_unfinished_match_has_no_fabricated_score(self):
        records = openligadb.parse_matches(fixture('openligadb_bl1.json'), 'bl1')
        werder = next(r for r in records if r['id'] == 'openligadb-83253')
        self.assertEqual(werder['status'], 'NS')
        self.assertIsNone(werder['home_score']); self.assertIsNone(werder['away_score'])
        self.assertEqual(werder['events'], [])


class TheSportsDbParsingTests(unittest.TestCase):
    def test_team_metadata(self):
        meta = thesportsdb.parse_team(fixture('thesportsdb_team_arsenal.json'))
        self.assertEqual(meta['name'], 'Arsenal')
        self.assertEqual(meta['venue'], 'Emirates Stadium')
        self.assertEqual(meta['formed_year'], 1892)
        self.assertEqual(meta['espn_id'], '359')
        self.assertIn('Arsenal FC', meta['aliases'])
        self.assertTrue(meta['badge'].startswith('https://'))

    def test_players_parse_and_staff_excluded(self):
        players = thesportsdb.parse_players(fixture('thesportsdb_players_arsenal.json'))
        self.assertEqual(len(players), 3)
        self.assertTrue(all(p['source'] == 'thesportsdb' for p in players))
        staff = {'player': [{'strPlayer': 'A Coach', 'strPosition': 'Manager', 'strTeam': 'Arsenal'}]}
        self.assertEqual(thesportsdb.parse_players(staff), [])

    def test_players_cross_sport_guard(self):
        # Audit cycle 95: Latavious Williams (Basketball, Center) was
        # filed as an Al Ittihad footballer because the stored team id
        # was the basketball club's. A roster payload stating any sport
        # other than Soccer must yield no players.
        poison = {'player': [
            {'strPlayer': 'Latavious Williams', 'strSport': 'Basketball',
             'strGender': 'Male', 'strPosition': 'Center',
             'strTeam': 'Al Ittihad', 'idPlayer': '34395771'},
            {'strPlayer': 'A Netballer', 'strSport': 'Netball',
             'strGender': 'Female', 'strPosition': 'GA',
             'strTeam': 'Nottingham Forest', 'idPlayer': '14860001'},
        ]}
        self.assertEqual(thesportsdb.parse_players(poison), [])

    def test_players_soccer_and_sportless_kept(self):
        # Only an explicit non-soccer sport drops a player: a Soccer
        # player is kept, and a payload without strSport (the Arsenal
        # fixture shape) is kept as before.
        mixed = {'player': [
            {'strPlayer': 'A Striker', 'strSport': 'Soccer',
             'strPosition': 'Forward', 'strTeam': 'Arsenal',
             'idPlayer': '1'},
            {'strPlayer': 'No Sport Field', 'strPosition': 'Midfielder',
             'strTeam': 'Arsenal', 'idPlayer': '2'},
            {'strPlayer': 'A Keeper', 'strSport': 'soccer',
             'strPosition': 'Goalkeeper', 'strTeam': 'Arsenal',
             'idPlayer': '3'},
        ]}
        kept = thesportsdb.parse_players(mixed)
        self.assertEqual([p['name'] for p in kept],
                         ['A Striker', 'No Sport Field', 'A Keeper'])


class MergeTests(unittest.TestCase):
    def test_priority_and_attribution(self):
        records = openligadb.parse_matches(fixture('openligadb_bl1.json'), 'bl1')
        incoming = next(r for r in records if r['id'] == 'openligadb-83237')
        incoming['home_score'] = 9  # a wrong lower-priority score must NOT win
        merged, changed = identity.merge_match(dict(ESPN_BAYERN), incoming)
        self.assertTrue(changed)
        self.assertEqual(merged['id'], 'espn-401000001')       # canonical id kept
        self.assertEqual(merged['home_score'], 1)              # ESPN score priority
        self.assertEqual(merged['sources']['openligadb'], 'openligadb-83237')
        self.assertEqual(merged['sources']['espn'], 'espn-401000001')
        self.assertEqual(len(merged['events']), 2)             # goals merged in

    def test_null_never_overwrites_and_identical_merge_is_unchanged(self):
        merged, changed = identity.merge_match(dict(ESPN_BAYERN), dict(ESPN_BAYERN))
        self.assertEqual(merged['home_score'], 1)
        sparse = {'id': 'openligadb-x', 'home': 'Bayern Munich', 'away': 'FC Cologne',
                  'home_score': None, 'away_score': None, 'status': 'FT', 'minute': None,
                  'kickoff': '2026-11-20T19:30:00Z', 'league': 'Bundesliga',
                  'country': 'Germany', 'source': 'openligadb', 'demo': False, 'events': []}
        merged2, _ = identity.merge_match(dict(ESPN_BAYERN), sparse)
        self.assertEqual(merged2['home_score'], 1)
        self.assertEqual(merged2['minute'], 90)


class DedupSyncTests(unittest.TestCase):
    """The core proof: merging a second provider inserts 0 duplicates,
    and re-running the same sync inserts 0 and merges 0."""
    def setUp(self):
        from services.api.db import PrimaryStore
        from services.api.sync.multi_provider import upsert_records
        self.upsert_records = upsert_records
        path = tmp_db('dedup')
        path.unlink(missing_ok=True)
        self.store = PrimaryStore(path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            server.save_match(c, dict(ESPN_BAYERN), 'espn')

    def _count(self):
        with self.store.connect() as c:
            return c.execute('SELECT COUNT(*) FROM matches').fetchone()[0]

    def test_cross_provider_sync_inserts_zero_duplicates(self):
        records = openligadb.parse_matches(fixture('openligadb_bl1.json'), 'bl1')
        self.assertEqual(self._count(), 1)
        report = self.upsert_records(self.store.connect, server.save_match, records, 'openligadb')
        # Bayern/Köln merges into the ESPN record; Werder/Gladbach is new.
        self.assertEqual(report['merged'], 1)
        self.assertEqual(report['inserted'], 1)
        self.assertEqual(self._count(), 2)
        with self.store.connect() as c:
            payload = json.loads(c.execute("SELECT payload FROM matches WHERE id='espn-401000001'").fetchone()['payload'])
        self.assertEqual(payload['sources']['openligadb'], 'openligadb-83237')
        # Second identical sync: nothing inserted, nothing merged.
        report2 = self.upsert_records(self.store.connect, server.save_match, records, 'openligadb')
        self.assertEqual(report2['inserted'], 0)
        self.assertEqual(report2['merged'], 0)
        self.assertEqual(report2['unchanged'], 2)
        self.assertEqual(self._count(), 2)


class TeamHubTests(unittest.TestCase):
    def setUp(self):
        from services.api.db import PrimaryStore
        from services.api.persistence import CanonicalStore
        self.primary_path = tmp_db('hub')
        self.canonical_path = tmp_db('hub-canonical')
        self.primary_path.unlink(missing_ok=True); self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        finished = {'id': 'espn-hub-1', 'home': 'Arsenal', 'away': 'Chelsea',
                    'home_score': 2, 'away_score': 0, 'status': 'FT', 'minute': 90,
                    'kickoff': '2026-11-20T20:00:00Z', 'league': 'Premier League',
                    'country': 'England', 'source': 'espn', 'demo': False, 'events': []}
        upcoming = {'id': 'espn-hub-2', 'home': 'Liverpool', 'away': 'Arsenal',
                    'home_score': None, 'away_score': None, 'status': 'NS', 'minute': None,
                    'kickoff': '2026-12-01T17:30:00Z', 'league': 'Premier League',
                    'country': 'England', 'source': 'espn', 'demo': False, 'events': []}
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            server.save_match(c, finished, 'espn'); server.save_match(c, upcoming, 'espn')
            c.execute("INSERT INTO events VALUES('ev-1','espn-hub-1',30,'goal','Goal','Arsenal','B. Saka','espn')")
        canonical = CanonicalStore(self.canonical_path)
        canonical.record_source('espn', 'lineup', 'espn-hub-1:arsenal',
                                {'team': 'Arsenal', 'fixture_id': 'espn-hub-1',
                                 'players': [{'name': 'B. Saka', 'starter': True, 'position': 'Forward', 'number': 7}]})
        canonical.ensure_entity('team', 'Arsenal',
                                {'badge': 'https://example.test/arsenal.png', 'venue': 'Emirates Stadium',
                                 'formed_year': 1892, 'aliases': ['Arsenal FC'], 'source': 'thesportsdb'},
                                entity_id='team:arsenal')

    def test_hub_aggregates_one_club(self):
        from datetime import datetime, timezone
        from services.api.team_hub import build_team_hub
        # Pin "now" before the fixture's kickoff: the stored dates are
        # fixed (2026-11-20 / 2026-12-01), so with the wall clock the
        # Dec-1 fixture eventually ages past the stale-fixture grace
        # and stops being "upcoming" (audit cycle 211). The test pins
        # 2026-11-25, when the Nov-20 match is a result and the Dec-1
        # match is still genuinely upcoming.
        now = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc).timestamp()
        hub = build_team_hub(self.store.connect, self.canonical_path,
                             'team:arsenal', now=now)
        self.assertIsNotNone(hub)
        self.assertEqual(hub['team']['name'], 'Arsenal')
        self.assertEqual(hub['team']['metadata']['venue'], 'Emirates Stadium')
        self.assertEqual(hub['stats']['played'], 1)
        self.assertEqual(hub['stats']['won'], 1)
        self.assertEqual(hub['stats']['points'], 3)
        self.assertEqual(hub['stats']['form'], ['W'])
        self.assertEqual(len(hub['results']), 1)
        self.assertEqual(len(hub['fixtures']), 1)
        self.assertEqual(hub['fixtures'][0]['home'], 'Liverpool')
        self.assertEqual(hub['top_scorers'], [{'player': 'B. Saka', 'goals': 1}])
        squad_names = [p['name'] for p in hub['squad']]
        self.assertIn('B. Saka', squad_names)
        saka = next(p for p in hub['squad'] if p['name'] == 'B. Saka')
        self.assertEqual(saka['appearances'], 1)

    def test_hub_resolves_slug_and_404s_unknown(self):
        from services.api.team_hub import build_team_hub
        self.assertIsNotNone(build_team_hub(self.store.connect, self.canonical_path, 'arsenal'))
        self.assertIsNone(build_team_hub(self.store.connect, self.canonical_path, 'team:no-such-club'))


class HttpSurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer
        server.init_db()
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); cls.httpd.server_close()

    def _get(self, path):
        with urllib.request.urlopen(f'http://127.0.0.1:{self.port}{path}', timeout=10) as resp:
            return resp.status, json.loads(resp.read())

    def test_health_ping_is_featherweight(self):
        status, body = self._get('/api/health/ping')
        self.assertEqual(status, 200)
        self.assertTrue(body['ok'])
        self.assertIn('ts', body)

    def test_hub_route_404_for_unknown_team(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get('/api/teams/team:definitely-not-a-club/hub')
        self.assertEqual(ctx.exception.code, 404)


if __name__ == '__main__':
    unittest.main()
