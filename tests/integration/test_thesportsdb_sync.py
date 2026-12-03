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


class ParseTeamSportGenderGuardTests(unittest.TestCase):
    """Sport/gender guard in identity matching (daily audit cycle 90).

    Poison rows filed 2026-11-29 because a namesake from another
    sport — or a women's team — shares the club's exact name, so the
    name-key check alone accepted it: Nottingham Forest Netball
    (idTeam 148600, "Nottingham Arena"), AS Monaco Basket (136263),
    Lille field hockey (151561), AFC Bournemouth Women (153814).
    Fixtures below mirror those live records (sport/gender/league
    as returned by lookupteam); the Monaco soccer control is
    synthetic (idTeam 999001) — only its sport/gender fields are
    under test. Every rejection test FAILS on the pre-guard code
    (name key alone matched) and passes with the guard.
    """

    NOTTINGHAM_NETBALL = {
        'idTeam': '148600', 'strTeam': 'Nottingham Forest',
        'strTeamAlternate': 'Nottingham Forest Netball',
        'strTeamShort': '', 'intFormedYear': '2025',
        'strSport': 'Netball', 'strGender': 'Female',
        'strLeague': 'UK Netball Superleague', 'strCountry': 'England',
        'strStadium': 'Nottingham Arena',
        'strLocation': 'Nottingham, England',
    }
    MONACO_BASKET = {
        'idTeam': '136263', 'strTeam': 'AS Monaco',
        'strTeamAlternate': '', 'strTeamShort': '',
        'strSport': 'Basketball', 'strGender': 'Male',
        'strLeague': 'French LNB Pro A', 'strCountry': 'Monaco',
        'strStadium': 'Salle Gaston Médecin',
    }
    BOURNEMOUTH_WOMEN = {
        'idTeam': '153814', 'strTeam': 'Bournemouth',
        'strTeamAlternate': 'AFC Bournemouth Women',
        'strTeamShort': '', 'strSport': 'Soccer', 'strGender': 'Female',
        'strLeague': "Women's Super League", 'strCountry': 'England',
        'strStadium': 'Vitality Stadium',
    }
    MONACO_SOCCER = {
        'idTeam': '999001', 'strTeam': 'AS Monaco',
        'strTeamAlternate': 'AS Monaco FC', 'strTeamShort': 'ASM',
        'strSport': 'Soccer', 'strGender': 'Male',
        'strLeague': 'French Ligue 1', 'strCountry': 'Monaco',
        'strStadium': 'Stade Louis II',
    }

    def test_netball_namesake_same_name_rejected(self):
        payload = {'teams': [self.NOTTINGHAM_NETBALL]}
        self.assertIsNone(
            thesportsdb.parse_team(payload, 'Nottingham Forest'))

    def test_basketball_namesake_same_name_rejected(self):
        payload = {'teams': [self.MONACO_BASKET]}
        self.assertIsNone(thesportsdb.parse_team(payload, 'AS Monaco'))

    def test_womens_soccer_same_name_rejected(self):
        payload = {'teams': [self.BOURNEMOUTH_WOMEN]}
        self.assertIsNone(thesportsdb.parse_team(payload, 'Bournemouth'))

    def test_mens_soccer_same_name_accepted(self):
        meta = thesportsdb.parse_team(
            {'teams': [self.MONACO_SOCCER]}, 'AS Monaco')
        self.assertIsNotNone(meta)
        self.assertEqual(meta['thesportsdb_id'], '999001')
        self.assertEqual(meta['venue'], 'Stade Louis II')

    def test_mixed_payload_skips_poison_and_picks_soccer(self):
        payload = {'teams': [self.MONACO_BASKET, self.MONACO_SOCCER]}
        meta = thesportsdb.parse_team(payload, 'AS Monaco')
        self.assertIsNotNone(meta)
        self.assertEqual(meta['thesportsdb_id'], '999001')

    def test_record_without_sport_or_gender_still_accepted(self):
        # Older fixtures / responses declare neither field — the guard
        # rejects only a positively wrong sport/gender, never an
        # absent one (REAL_MADRID fixture carries neither).
        meta = thesportsdb.parse_team({'teams': [REAL_MADRID]}, 'Real Madrid')
        self.assertIsNotNone(meta)
        self.assertEqual(meta['thesportsdb_id'], '108559')

    def test_sport_and_gender_match_case_insensitively(self):
        team = dict(self.MONACO_SOCCER, strSport='SOCCER', strGender='MALE')
        self.assertIsNotNone(
            thesportsdb.parse_team({'teams': [team]}, 'AS Monaco'))
        team = dict(self.MONACO_SOCCER, strSport='NETBALL')
        self.assertIsNone(
            thesportsdb.parse_team({'teams': [team]}, 'AS Monaco'))

    def test_fetch_team_files_nothing_when_only_poison_returns(self):
        # End-to-end sync path: the only searchteams result for the
        # name is the netball namesake, so fetch_team returns None
        # (not_found, no poison filed) instead of the poison row.
        calls = []

        def fake_fetch(url):
            import urllib.parse
            calls.append(urllib.parse.parse_qs(
                urllib.parse.urlparse(url).query)['t'][0])
            return {'teams': [self.NOTTINGHAM_NETBALL]}

        with mock.patch.object(thesportsdb, '_fetch_json', fake_fetch):
            self.assertIsNone(thesportsdb.fetch_team('Nottingham Forest'))
        self.assertEqual(calls, ['Nottingham Forest'])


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

    def test_team_entity_stores_country_and_league_from_metadata(self):
        # Audit cycle 128: parse_team already returns country/league,
        # but sync_team dropped them — /api/catalog/teams (and the
        # /api/search fallback) read country from the entity
        # attributes, so every canonical team showed country ''.
        result = self.run_sync(lambda name: fake_meta('Inter', '108555'),
                               lambda tid: [])
        self.assertEqual(result['status'], 'succeeded')
        team = self.store.get_entity('team', 'team:inter')
        self.assertIsNotNone(team)
        attrs = team.get('attributes') or {}
        self.assertEqual(attrs.get('country'), 'X')
        self.assertEqual(attrs.get('league'), 'Some League')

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


class FetchTeamRetryTests(unittest.TestCase):
    """fetch_team retries search spellings (live defects, 2026-11-29).

    TheSportsDB searchteams.php is spelling-sensitive in ways the
    canonical team_key is not — verified live with curl before this
    fix: "Paris Saint-Germain" (hyphenated) returns {"teams": null}
    while "Paris Saint Germain" returns the real club, and "FC Porto"
    returns ONLY the women's volleyball namesake while "Porto" returns
    the men's soccer club. A targeted sync-metadata dispatch for both
    clubs failed with not_found / 0 players before this fix. Every
    retry is still identity-verified against the ORIGINAL name, so a
    namesake can never be filed under the requested club.
    """

    PSG = {
        # Live searchteams.php?t=Paris Saint Germain response, verified
        # with curl 2026-11-29 (stadium/location/formed year captured).
        'idTeam': '133714', 'idESPN': '160', 'idAPIfootball': '85',
        'strTeam': 'Paris Saint-Germain',
        'strTeamAlternate': 'Paris Saint-Germain Football Club, PSG, '
                            'Paris Saint Germain, Paris St Germain, Paris SG',
        'strTeamShort': 'PSG', 'intFormedYear': '1970', 'strSport': 'Soccer',
        'strLeague': 'French Ligue 1', 'strCountry': 'France',
        'strStadium': 'Parc des Princes', 'strLocation': 'Paris, France',
    }
    PORTO_WOMEN = {
        'idTeam': '157133', 'strTeam': 'FC Porto Women',
        'strTeamAlternate': '', 'strTeamShort': '', 'intFormedYear': '0',
        'strSport': 'Volleyball', 'strLeague': '_No League Volleyball',
        'strCountry': '', 'strStadium': '',
    }
    PORTO = {
        # Live searchteams.php?t=Porto response, verified with curl
        # 2026-11-29 (alternates/stadium/location/formed year captured).
        'idTeam': '134114', 'strTeam': 'Porto',
        'strTeamAlternate': 'Futebol Clube do Porto, FC Porto, Oporto',
        'strTeamShort': 'POR', 'intFormedYear': '1893', 'strSport': 'Soccer',
        'strLeague': 'Portuguese Primeira Liga', 'strCountry': 'Portugal',
        'strStadium': 'Estádio do Dragão', 'strLocation': 'Porto, Portugal',
    }
    PSG_TALON = {
        'idTeam': '148003', 'strTeam': 'PSG Talon', 'strTeamAlternate': '',
        'strTeamShort': '', 'intFormedYear': '2020', 'strSport': 'ESports',
        'strLeague': 'League of Legends Pacific Championship Series',
        'strCountry': '', 'strStadium': '',
    }

    def run_fetch(self, by_query):
        """Stub _fetch_json with a dict query -> payload; return (calls, fetch)."""
        import urllib.parse
        calls = []

        def fake_fetch(url):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)['t'][0]
            calls.append(query)
            return by_query[query]

        return calls, fake_fetch

    def test_psg_hyphenated_retries_space_spelling(self):
        calls, fake = self.run_fetch({
            'Paris Saint-Germain': {'teams': None},
            'Paris Saint Germain': {'teams': [self.PSG]},
        })
        with mock.patch.object(thesportsdb, '_fetch_json', fake):
            meta = thesportsdb.fetch_team('Paris Saint-Germain')
        self.assertEqual(calls, ['Paris Saint-Germain', 'Paris Saint Germain'])
        self.assertIsNotNone(meta)
        self.assertEqual(meta['name'], 'Paris Saint-Germain')
        self.assertEqual(meta['thesportsdb_id'], '133714')
        self.assertEqual(meta['venue'], 'Parc des Princes')
        self.assertEqual(meta['venue_location'], 'Paris, France')

    def test_fc_porto_retries_bare_name_and_rejects_women_namesake(self):
        calls, fake = self.run_fetch({
            'FC Porto': {'teams': [self.PORTO_WOMEN]},
            'Porto': {'teams': [self.PORTO]},
        })
        with mock.patch.object(thesportsdb, '_fetch_json', fake):
            meta = thesportsdb.fetch_team('FC Porto')
        self.assertEqual(calls, ['FC Porto', 'Porto'])
        self.assertIsNotNone(meta)
        self.assertEqual(meta['name'], 'Porto')
        self.assertEqual(meta['thesportsdb_id'], '134114')
        self.assertEqual(meta['venue'], 'Estádio do Dragão')
        self.assertEqual(meta['venue_location'], 'Porto, Portugal')

    def test_retry_never_accepts_namesake(self):
        # "PSG" returns only the eSports namesake; no retry spelling
        # exists for it, and the namesake must never be filed as PSG.
        calls, fake = self.run_fetch({'PSG': {'teams': [self.PSG_TALON]}})
        with mock.patch.object(thesportsdb, '_fetch_json', fake):
            self.assertIsNone(thesportsdb.fetch_team('PSG'))
        self.assertEqual(calls, ['PSG'])

    def test_first_spelling_hit_makes_one_call(self):
        calls, fake = self.run_fetch(
            {'Real Madrid': {'teams': [REAL_MADRID]}})
        with mock.patch.object(thesportsdb, '_fetch_json', fake):
            meta = thesportsdb.fetch_team('Real Madrid')
        self.assertEqual(calls, ['Real Madrid'])
        self.assertEqual(meta['thesportsdb_id'], '108559')

    def test_search_spellings_variants(self):
        self.assertEqual(
            thesportsdb.search_spellings('Paris Saint-Germain'),
            ['Paris Saint-Germain', 'Paris Saint Germain'])
        self.assertEqual(
            thesportsdb.search_spellings('FC Porto'), ['FC Porto', 'Porto'])
        self.assertEqual(thesportsdb.search_spellings('Inter'), ['Inter'])
        self.assertEqual(
            thesportsdb.search_spellings('Real Madrid CF'),
            ['Real Madrid CF', 'Real Madrid'])


class SyncLimitTests(unittest.TestCase):
    """Cycle 111: --limit counts ATTEMPTED clubs, not list positions.

    Live 2026-12-03: after the 06:15Z deploy the boot metadata pass
    landed only 4 clubs (Clermont, Hamburg, Metz, Schalke) and the
    canonical store froze at 34 entities -- the shared free test key
    ("123"; no THESPORTSDB_KEY is set on Render) died partway through
    the all-at-once boot run, and the next full run is the 7-day tick,
    so the directory stayed at 4 clubs. The fix tops the metadata up
    incrementally (3 clubs per 30-min tick), which only works when the
    limit counts clubs actually attempted: slicing the first N of the
    appearance-ordered list would keep re-selecting the already-covered
    biggest clubs and sync nothing, forever.
    """

    def setUp(self):
        self.store = CanonicalStore(
            Path(tempfile.mkdtemp()) / 'canonical.db', backend='sqlite')
        self.attempted = []

    def _club(self, name, team_id, count=10):
        return {'key': team_key(name), 'count': count,
                'variants': [{'id': team_id, 'name': name}]}

    def _cover(self, name, team_id, player, player_id):
        self.store.ensure_entity('team', name, {'source': 'thesportsdb'},
                                 entity_id=team_id)
        self.store.ensure_entity('player', player, {'team': name},
                                 entity_id=player_id)

    def _run(self, clubs, limit):
        def fake_sync_club(store, club, connect=None):
            self.attempted.append(club['variants'][0]['name'])
            return {'team': club['variants'][0]['name'],
                    'status': 'succeeded', 'players': 1}

        with mock.patch.object(sync, 'sync_club', fake_sync_club), \
             mock.patch.object(sync.time, 'sleep', lambda *a: None):
            return sync.run_clubs(self.store, clubs, limit=limit,
                                  skip_existing=True, connect=None)

    def test_limit_counts_attempted_not_positions(self):
        self._cover('Arsenal', 'team:arsenal', 'Bukayo Saka', 'player:saka')
        self._cover('Chelsea', 'team:chelsea', 'Cole Palmer', 'player:palmer')
        clubs = [self._club('Arsenal', 'team:arsenal', 140),
                 self._club('Chelsea', 'team:chelsea', 130),
                 self._club('Real Madrid', 'team:real-madrid', 120),
                 self._club('Liverpool', 'team:liverpool', 110),
                 self._club('Manchester City', 'team:man-city', 100)]
        report = self._run(clubs, limit=2)
        # The two covered clubs are skipped, then the NEXT TWO uncovered
        # clubs are attempted -- the limit did not burn on the skips.
        self.assertEqual(self.attempted, ['Real Madrid', 'Liverpool'])
        self.assertEqual(report['succeeded'], 2)
        self.assertEqual(report['skipped'], 2)
        self.assertEqual(report['teams'], 4)

    def test_limit_zero_attempts_everything_uncovered(self):
        clubs = [self._club('Real Madrid', 'team:real-madrid', 120),
                 self._club('Liverpool', 'team:liverpool', 110),
                 self._club('Manchester City', 'team:man-city', 100)]
        report = self._run(clubs, limit=0)
        self.assertEqual(self.attempted,
                         ['Real Madrid', 'Liverpool', 'Manchester City'])
        self.assertEqual(report['succeeded'], 3)


if __name__ == '__main__':
    unittest.main()
