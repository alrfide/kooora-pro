"""TheSportsDB identity-verified resolution + club-level sync.

Guards two live defects found on 2026-11-29:

* fetch_team took searchteams.php result [0] blindly. Searching
  "Inter" returns ONLY CF Intercity (a Spanish namesake), whose squad
  would have been filed under Inter. parse_team now verifies identity
  by canonical team_key (own name or any alternate) and returns None
  when nothing in the payload IS the requested club.
* The weekly sync walked primary teams alphabetically, one API pass
  per spelling variant, re-burning the free key's quota on covered
  early-alphabet clubs while Inter / Real Madrid / Liverpool /
  Manchester City had zero stored players. The sync is now grouped
  by club, ordered by match appearances, and skips covered clubs
  without any API call.

Everything here is offline: provider payloads are literal dicts and
the sync tests stub thesportsdb.fetch_team / fetch_squad.
"""
import sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.persistence import CanonicalStore
from services.api.providers import thesportsdb
from services.api.providers.identity import team_key
from services.workers import sync_thesportsdb as sync


INTERCITY = {
    'idTeam': '140743', 'strTeam': 'Intercity',
    'strTeamAlternate': 'CF Intercity', 'strTeamShort': 'INT',
    'strLeague': 'Spanish Segunda RFEF', 'strCountry': 'Spain',
    'strStadium': 'Estadio Antonio Solana', 'intFormedYear': '1990',
}
# The real Inter as TheSportsDB names it; its own-name key does NOT
# reduce to "inter" (the leading "Football" token survives), so only
# the alternate names can verify it — that is the path under test.
INTER_MILAN = {
    'idTeam': '108555', 'strTeam': 'Football Club Internazionale Milano',
    'strTeamAlternate': 'Inter Milan, Inter, FC Internazionale Milano',
    'strTeamShort': 'INT', 'strLeague': 'Italian Serie A',
    'strCountry': 'Italy', 'strStadium': 'San Siro', 'intFormedYear': '1908',
}
REAL_MADRID = {
    'idTeam': '108559', 'strTeam': 'Real Madrid CF',
    'strTeamAlternate': 'Real Madrid, Los Blancos', 'strTeamShort': 'RMA',
    'strLeague': 'Spanish La Liga', 'strCountry': 'Spain',
    'strStadium': 'Estadio Santiago Bernabéu', 'intFormedYear': '1902',
}


class ParseTeamIdentityTests(unittest.TestCase):
    def test_namesake_only_payload_returns_none(self):
        payload = {'teams': [INTERCITY]}
        self.assertIsNone(thesportsdb.parse_team(payload, 'Inter'))

    def test_scans_all_results_and_matches_via_alternate(self):
        payload = {'teams': [INTERCITY, INTER_MILAN]}
        meta = thesportsdb.parse_team(payload, 'Inter')
        self.assertIsNotNone(meta)
        self.assertEqual(meta['name'], 'Football Club Internazionale Milano')
        self.assertEqual(meta['thesportsdb_id'], '108555')

    def test_exact_name_match(self):
        meta = thesportsdb.parse_team({'teams': [REAL_MADRID]}, 'Real Madrid')
        self.assertIsNotNone(meta)
        self.assertEqual(meta['name'], 'Real Madrid CF')

    def test_unrelated_request_returns_none(self):
        payload = {'teams': [INTERCITY, INTER_MILAN]}
        self.assertIsNone(thesportsdb.parse_team(payload, 'Chelsea'))

    def test_legacy_without_request_returns_first_result(self):
        payload = {'teams': [INTERCITY, INTER_MILAN]}
        meta = thesportsdb.parse_team(payload)
        self.assertEqual(meta['name'], 'Intercity')
        self.assertEqual(thesportsdb.parse_team({'teams': []}), None)

    def test_venue_location_reads_current_str_location_key(self):
        # Regression (live 2026-11-29): current searchteams responses
        # carry the stadium location ONLY as strLocation — there is no
        # strStadiumLocation key at all — and parse_team read only the
        # retired key, so every stored club had venue_location=null
        # (Neon: 0 of 160 team entities) while venue itself was fine
        # (151 of 160). Payload shape below mirrors the live Arsenal
        # response.
        team = dict(REAL_MADRID)
        team['strLocation'] = 'Madrid'
        meta = thesportsdb.parse_team({'teams': [team]}, 'Real Madrid')
        self.assertEqual(meta['venue'], 'Estadio Santiago Bernabéu')
        self.assertEqual(meta['venue_location'], 'Madrid')

    def test_venue_location_legacy_key_still_wins_when_present(self):
        team = dict(REAL_MADRID)
        team['strStadiumLocation'] = 'Chamartín, Madrid'
        team['strLocation'] = 'Madrid'
        meta = thesportsdb.parse_team({'teams': [team]}, 'Real Madrid')
        self.assertEqual(meta['venue_location'], 'Chamartín, Madrid')

    def test_venue_location_missing_everywhere_stays_none(self):
        meta = thesportsdb.parse_team({'teams': [REAL_MADRID]}, 'Real Madrid')
        self.assertIsNone(meta['venue_location'])


def fake_meta(name, tsdb_id='999'):
    return {'name': name, 'short_name': None, 'aliases': [], 'badge': None,
            'logo': None, 'venue': 'Some Stadium', 'venue_location': None,
            'formed_year': 1900, 'league': 'Some League', 'country': 'X',
            'thesportsdb_id': tsdb_id, 'espn_id': None,
            'api_football_id': None, 'source': 'thesportsdb'}


def fake_player(name, tsdb_id):
    return {'name': name, 'position': 'Forward', 'nationality': 'X',
            'date_of_birth': None, 'photo': None, 'team': 'ignored',
            'thesportsdb_id': tsdb_id, 'source': 'thesportsdb'}


class SyncHelpersTests(unittest.TestCase):
    def setUp(self):
        self.store = CanonicalStore(
            Path(tempfile.mkdtemp()) / 'canonical.db', backend='sqlite')

    def test_group_clubs_dedupes_variants_and_orders_by_count(self):
        rows = [{'id': 'team:inter', 'name': 'Inter'},
                {'id': 'team:arsenal', 'name': 'Arsenal'},
                {'id': 'team:internazionale', 'name': 'Internazionale'}]
        counts = {'team:inter': 100, 'team:internazionale': 52,
                  'team:arsenal': 140}
        clubs = sync.group_clubs(rows, counts)
        self.assertEqual(len(clubs), 2)
        self.assertEqual(clubs[0]['key'], 'inter')
        self.assertEqual(clubs[0]['count'], 152)
        self.assertEqual([v['name'] for v in clubs[0]['variants']],
                         ['Inter', 'Internazionale'])
        self.assertEqual(clubs[1]['key'], 'arsenal')
        self.assertEqual(clubs[1]['count'], 140)

    def test_club_is_covered_needs_players_and_team_entity(self):
        self.store.ensure_entity('team', 'Arsenal', {'source': 'thesportsdb'},
                                 entity_id='team:arsenal')
        self.store.ensure_entity('player', 'Bukayo Saka', {'team': 'Arsenal'},
                                 entity_id='player:saka')
        # Players stored, but no team entity for the variant id.
        self.store.ensure_entity('player', 'Cole Palmer', {'team': 'Chelsea'},
                                 entity_id='player:palmer')
        # Team entity stored, but no players under the club key.
        self.store.ensure_entity('team', 'Everton', {'source': 'thesportsdb'},
                                 entity_id='team:everton')
        covered = sync.covered_team_keys(self.store)
        team_ids = sync.existing_team_entity_ids(self.store)

        def club(name, team_id):
            return {'key': team_key(name), 'count': 1,
                    'variants': [{'id': team_id, 'name': name}]}

        self.assertTrue(sync.club_is_covered(
            club('Arsenal', 'team:arsenal'), covered, team_ids))
        self.assertFalse(sync.club_is_covered(
            club('Chelsea', 'team:chelsea'), covered, team_ids))
        self.assertFalse(sync.club_is_covered(
            club('Everton', 'team:everton'), covered, team_ids))

    def test_players_filed_under_variant_spelling_cover_the_club(self):
        self.store.ensure_entity('team', 'Inter Milan',
                                 {'source': 'thesportsdb'},
                                 entity_id='team:inter')
        self.store.ensure_entity('player', 'Lautaro Martínez',
                                 {'team': 'Internazionale'},
                                 entity_id='player:lautaro')
        covered = sync.covered_team_keys(self.store)
        team_ids = sync.existing_team_entity_ids(self.store)
        club = {'key': 'inter', 'count': 152, 'variants': [
            {'id': 'team:inter', 'name': 'Inter'},
            {'id': 'team:internazionale', 'name': 'Internazionale'}]}
        self.assertTrue(sync.club_is_covered(club, covered, team_ids))


class SyncClubTests(unittest.TestCase):
    def setUp(self):
        self.store = CanonicalStore(
            Path(tempfile.mkdtemp()) / 'canonical.db', backend='sqlite')
        self.club = {'key': 'inter', 'count': 152, 'variants': [
            {'id': 'team:inter', 'name': 'Inter'},
            {'id': 'team:internazionale', 'name': 'Internazionale'}]}

    def run_sync(self, fetch_team, fetch_squad):
        with mock.patch.object(thesportsdb, 'fetch_team', fetch_team), \
             mock.patch.object(thesportsdb, 'fetch_squad', fetch_squad), \
             mock.patch.object(sync.time, 'sleep', lambda *a: None):
            return sync.sync_club(self.store, self.club)

    def test_variant_retry_resolves_and_files_under_resolved_spelling(self):
        calls = []

        def fetch_team(name):
            calls.append(name)
            return None if name == 'Inter' else fake_meta('Inter Milan', '108555')

        result = self.run_sync(fetch_team,
                               lambda tid: [fake_player('Lautaro Martínez', 'p1')])
        self.assertEqual(calls, ['Inter', 'Internazionale'])
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(result['team'], 'Inter')
        self.assertEqual(result['resolved_as'], 'Internazionale')
        self.assertEqual(result['players'], 1)
        # Team entity under the FIRST variant's primary id...
        self.assertIsNotNone(self.store.get_entity('team', 'team:inter'))
        # ...players filed under the spelling that resolved.
        players = sync._catalogue(self.store, 'player')
        self.assertEqual(len(players), 1)
        self.assertEqual(players[0]['attributes']['team'], 'Internazionale')
        self.assertIn('inter', sync.covered_team_keys(self.store))

    def test_first_spelling_success_has_no_resolved_as(self):
        result = self.run_sync(lambda name: fake_meta('Inter', '108555'),
                               lambda tid: [])
        self.assertEqual(result['status'], 'succeeded')
        self.assertNotIn('resolved_as', result)

    def test_all_spellings_unresolved_is_not_found_and_stores_nothing(self):
        result = self.run_sync(lambda name: None, lambda tid: [])
        self.assertEqual(result['status'], 'not_found')
        self.assertIsNone(self.store.get_entity('team', 'team:inter'))
        self.assertEqual(sync._catalogue(self.store, 'player'), [])

    def test_provider_error_aborts_club(self):
        def fetch_team(name):
            raise thesportsdb.TheSportsDbError('throttled')

        result = self.run_sync(fetch_team, lambda tid: [])
        self.assertEqual(result['status'], 'failed')
        self.assertIn('throttled', result['error'])


if __name__ == '__main__':
    unittest.main()
