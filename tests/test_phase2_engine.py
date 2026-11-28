"""Phase 2: FreeSportsDataEngine, football.json backbone, football-data skeleton.

Engine tests use fakes only (fetchers, clock, sleep, spawn) — no
network. football.json parsing tests run against REAL payloads
recorded live on 2026-11-28 (tests/fixtures/football_json_*.json are
excerpts of the actual CC0 season files, including the Serie A
bare-list score variant and an unplayed Ligue 1 match). football-data
fixtures are hand-built in the documented v4 schema because the
adapter ships disabled pending the owner's free token — the tests
prove it makes ZERO network calls while disabled.
"""
import json, os, subprocess, sys, unittest, urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('DATABASE_PATH', str(Path('/tmp') / 'kooora-phase2-shared.db'))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(Path('/tmp') / 'kooora-phase2-shared-canonical.db'))
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'integration' / 'api'))

from integration.engine import FreeSportsDataEngine, DomainCache, ProviderHealth, season_window
from integration.engine import cache_policy
from integration.engine.retry import backoff_delay, call_with_retry
from integration.providers import football_data, football_json
from integration.providers.base import FIELD_PRIORITY, REGISTRY, provider_rank, providers_for
import server

FIXTURES = ROOT / 'tests' / 'fixtures'
def fixture(name): return json.loads((FIXTURES / name).read_text(encoding='utf-8'))


class FakeClock:
    def __init__(self, start=1_000_000.0): self.now = start
    def __call__(self): return self.now
    def advance(self, seconds): self.now += seconds


class FakeBacking:
    def __init__(self): self.store = {}; self.ttls = {}
    def get(self, key, default=None): return self.store.get(key, default)
    def set(self, key, value, ttl=None): self.store[key] = value; self.ttls[key] = ttl; return True
    def delete(self, key): self.store.pop(key, None)


class CachePolicyTests(unittest.TestCase):
    def test_policy_matches_audit_table(self):
        self.assertEqual(cache_policy.ttl_for('live_scores'), 30)
        self.assertEqual(cache_policy.ttl_for('fixtures_today'), 120)
        self.assertEqual(cache_policy.ttl_for('fixtures'), 3600)
        self.assertEqual(cache_policy.ttl_for('standings'), 900)
        self.assertEqual(cache_policy.ttl_for('news'), 1800)
        self.assertEqual(cache_policy.ttl_for('team_metadata'), 86400)

    def test_final_results_never_expire(self):
        self.assertIsNone(cache_policy.ttl_for('results'))
        self.assertTrue(cache_policy.is_fresh('results', 1.0, now=10 ** 12))

    def test_freshness_window(self):
        self.assertTrue(cache_policy.is_fresh('standings', 1000.0, now=1500.0))
        self.assertFalse(cache_policy.is_fresh('standings', 1000.0, now=2000.0))
        self.assertFalse(cache_policy.is_fresh('standings', None, now=1000.0))


class DomainCacheTests(unittest.TestCase):
    def test_put_get_fresh_and_stale(self):
        clock = FakeClock()
        cache = DomainCache(clock=clock)
        cache.put('standings', 'eng.1', [{'team': 'Arsenal'}], source='espn')
        entry = cache.get_fresh('standings', 'eng.1')
        self.assertEqual(entry['items'], [{'team': 'Arsenal'}])
        self.assertEqual(entry['source'], 'espn')
        clock.advance(1000)  # past the 900 s standings TTL
        self.assertIsNone(cache.get_fresh('standings', 'eng.1'))
        stale = cache.get_entry('standings', 'eng.1')
        self.assertIsNotNone(stale)  # stale survives as labelled fallback
        self.assertEqual(stale['items'], [{'team': 'Arsenal'}])

    def test_domain_wide_invalidation_reaches_backing_cache(self):
        backing = FakeBacking()
        cache = DomainCache(backing, clock=FakeClock())
        cache.put('standings', 'eng.1', [1], source='espn')
        cache.put('standings', 'esp.1', [2], source='espn')
        cache.put('news', 'eng.1', [3], source='espn')
        cache.invalidate('standings')
        self.assertIsNone(cache.get_entry('standings', 'eng.1'))
        self.assertIsNone(cache.get_entry('standings', 'esp.1'))
        self.assertIsNotNone(cache.get_entry('news', 'eng.1'))
        cache.invalidate('news', 'eng.1')
        self.assertIsNone(cache.get_entry('news', 'eng.1'))

    def test_legacy_entry_without_timestamp_counts_fresh(self):
        backing = FakeBacking()
        backing.set('provider:espn_standings:eng.1', {'items': [{'team': 'Arsenal'}]}, 30)
        cache = DomainCache(backing, key_for=lambda d, k: 'provider:espn_standings:' + k,
                            clock=FakeClock())
        self.assertIsNotNone(cache.get_fresh('standings', 'eng.1'))


class RetryTests(unittest.TestCase):
    def test_backoff_schedule_and_cap(self):
        self.assertEqual(backoff_delay(0, jitter=0), 0.25)
        self.assertEqual(backoff_delay(1, jitter=0), 0.5)
        self.assertEqual(backoff_delay(2, jitter=0), 1.0)
        self.assertEqual(backoff_delay(10, jitter=0), 4.0)

    def test_succeeds_after_transient_failures(self):
        sleeps, attempts = [], {'n': 0}
        def flaky():
            attempts['n'] += 1
            if attempts['n'] < 3: raise ConnectionError('boom')
            return 'ok'
        out = call_with_retry(flaky, provider='espn', retries=2,
                              sleep=sleeps.append, jitter=lambda: 0.0)
        self.assertEqual(out, 'ok')
        self.assertEqual(sleeps, [0.25, 0.5])

    def test_exhaustion_reraises_original_and_records_health(self):
        health = ProviderHealth()
        def dead(): raise ValueError('provider down')
        with self.assertRaises(ValueError):
            call_with_retry(dead, provider='espn', retries=1,
                            sleep=lambda s: None, jitter=lambda: 0.0, health=health)
        self.assertEqual(health.status('espn'), 'degraded')


class HealthTests(unittest.TestCase):
    def test_status_transitions(self):
        health = ProviderHealth(clock=FakeClock())
        self.assertEqual(health.status('espn'), 'unknown')
        health.record_success('espn', 12.0)
        self.assertEqual(health.status('espn'), 'healthy')
        health.record_failure('espn', RuntimeError('x'))
        self.assertEqual(health.status('espn'), 'degraded')
        health.record_failure('espn', RuntimeError('x'))
        health.record_failure('espn', RuntimeError('x'))
        self.assertEqual(health.status('espn'), 'down')
        health.record_success('espn', 9.0)
        self.assertEqual(health.status('espn'), 'healthy')

    def test_snapshot_shape_and_sink(self):
        events = []
        health = ProviderHealth(sink=events.append, clock=FakeClock())
        health.record_failure('openligadb', RuntimeError('timeout'))
        snap = health.snapshot()
        self.assertEqual(snap['providers'][0]['provider'], 'openligadb')
        self.assertIn('timeout', snap['providers'][0]['last_error'])
        self.assertEqual(events[0]['ok'], False)
        # A broken sink must never break health recording.
        noisy = ProviderHealth(sink=lambda e: (_ for _ in ()).throw(RuntimeError('sink down')))
        noisy.record_success('espn', 1.0)
        self.assertEqual(noisy.status('espn'), 'healthy')


def make_engine(clock, spawned, **fetchers):
    return FreeSportsDataEngine(
        cache=DomainCache(clock=clock), health=ProviderHealth(clock=clock),
        spawn=lambda fn: spawned.append(fn), clock=clock,
        sleep=lambda s: None, **fetchers)


class EngineStandingsTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock(); self.spawned = []
        self.calls = {'n': 0}; self.rows = [{'team': 'Arsenal', 'points': 28}]
        def fetch(slug):
            self.calls['n'] += 1
            return list(self.rows)
        self.engine = make_engine(self.clock, self.spawned, standings_fetcher=fetch)

    def test_fetch_then_cache_then_stale_while_revalidate(self):
        first = self.engine.standings('eng.1')
        self.assertEqual(first['items'], self.rows)
        self.assertFalse(first['stale']); self.assertIsNotNone(first['updated_at'])
        self.assertEqual(self.engine.standings('eng.1')['items'], self.rows)
        self.assertEqual(self.calls['n'], 1)  # second read served from cache
        self.rows = [{'team': 'Arsenal', 'points': 31}]
        self.clock.advance(1000)  # past standings TTL
        stale = self.engine.standings('eng.1')
        self.assertTrue(stale['stale'])
        self.assertEqual(stale['items'][0]['points'], 28)  # stale served, labelled
        self.assertEqual(len(self.spawned), 1)
        self.spawned[0]()  # background refresh lands
        refreshed = self.engine.standings('eng.1')
        self.assertFalse(refreshed['stale'])
        self.assertEqual(refreshed['items'][0]['points'], 31)

    def test_failure_with_stale_cache_serves_stale(self):
        self.engine.standings('eng.1')
        self.clock.advance(1000)
        self.engine._standings_fetcher = lambda slug: (_ for _ in ()).throw(RuntimeError('down'))
        result = self.engine.standings('eng.1')
        self.assertTrue(result['stale'])
        self.assertEqual(result['items'], self.rows)

    def test_failure_without_cache_propagates(self):
        engine = make_engine(self.clock, [],
                             standings_fetcher=lambda slug: (_ for _ in ()).throw(RuntimeError('down')))
        with self.assertRaises(RuntimeError):
            engine.standings('eng.1')
        self.assertEqual(engine.health.status('espn'), 'degraded')

    def test_note_results_changed_invalidates_standings(self):
        self.engine.standings('eng.1')
        self.engine.note_results_changed()
        self.engine.standings('eng.1')
        self.assertEqual(self.calls['n'], 2)


class EngineNewsTests(unittest.TestCase):
    def test_per_league_isolation_and_caching(self):
        clock = FakeClock(); spawned = []
        calls = {'eng.1': 0, 'ger.1': 0}
        def fetch(slug, limit):
            calls[slug] += 1
            if slug == 'ger.1': raise RuntimeError('league down')
            return [{'headline': f'{slug} news', 'link': f'https://x/{slug}'}]
        engine = make_engine(clock, spawned, news_fetcher=fetch)
        result = engine.news_for_leagues(['eng.1', 'ger.1'], 50)
        self.assertEqual(result['failures'], 1)
        self.assertEqual(result['leagues']['eng.1']['items'][0]['headline'], 'eng.1 news')
        self.assertNotIn('ger.1', result['leagues'])
        self.assertIsNotNone(result['updated_at'])
        engine.news_for_leagues(['eng.1', 'ger.1'], 50)
        self.assertEqual(calls['eng.1'], 1)  # fresh cache: no refetch inside the 30 min policy

    def test_stale_news_served_and_refresh_spawned(self):
        clock = FakeClock(); spawned = []
        engine = make_engine(clock, spawned,
                             news_fetcher=lambda slug, limit: [{'headline': 'old'}])
        engine.news_for_leagues(['eng.1'], 50)
        clock.advance(2000)  # past the 30 min news TTL
        result = engine.news_for_leagues(['eng.1'], 50)
        self.assertTrue(result['stale'])
        self.assertEqual(result['leagues']['eng.1']['items'][0]['headline'], 'old')
        self.assertEqual(len(spawned), 1)


class EngineSummaryTests(unittest.TestCase):
    def test_finished_summary_outlives_live_summary(self):
        clock = FakeClock(); spawned = []
        calls = {'n': 0}
        def fetch(slug, event_id):
            calls['n'] += 1
            return {'events': [], 'lineups': [], 'statistics': [], 'source': 'espn'}
        engine = make_engine(clock, spawned, summary_fetcher=fetch)
        engine.summary('eng.1', '1', finished=True)
        engine.summary('eng.1', '2', finished=False)
        self.assertEqual(calls['n'], 2)
        clock.advance(1000)  # past live TTL (120 s), far inside finished TTL (24 h)
        engine.summary('eng.1', '1', finished=True)
        self.assertEqual(len(spawned), 0)
        engine.summary('eng.1', '2', finished=False)
        self.assertEqual(len(spawned), 1)  # live summary revalidates in background

    def test_legacy_raw_summary_entry_is_honoured(self):
        backing = FakeBacking()
        legacy = {'match_id': '401879233', 'events': [{'type': 'goal'}],
                  'lineups': [], 'statistics': [], 'venue': None,
                  'attendance': None, 'source': 'espn'}
        backing.set('provider:espn_summary:eng.1:401879233', legacy, 30)
        def key_for(domain, key):
            return 'provider:espn_summary:' + key
        engine = FreeSportsDataEngine(
            cache=DomainCache(backing, key_for=key_for, clock=FakeClock()),
            health=ProviderHealth(),
            summary_fetcher=lambda slug, eid: (_ for _ in ()).throw(AssertionError('must not fetch')),
            sleep=lambda s: None)
        self.assertEqual(engine.summary('eng.1', '401879233', finished=True), legacy)


STORE = [
    {'id': 'm1', 'home': 'Arsenal', 'away': 'Chelsea', 'status': 'FT', 'home_score': 2,
     'away_score': 0, 'kickoff': '2024-10-05T16:30:00Z', 'league': 'Premier League',
     'source': 'football-json', 'sources': {'football-json': 'fj-1'}, 'demo': False, 'events': []},
    {'id': 'm2', 'home': 'Liverpool', 'away': 'Arsenal', 'status': 'NS', 'home_score': None,
     'away_score': None, 'kickoff': '2026-12-01T20:00:00Z', 'league': 'Premier League',
     'source': 'espn', 'demo': False, 'events': []},
    {'id': 'm3', 'home': 'Real Madrid', 'away': 'Barcelona', 'status': '1H', 'home_score': 1,
     'away_score': 0, 'kickoff': '2026-11-28T18:00:00Z', 'league': 'La Liga',
     'source': 'espn', 'demo': False, 'events': []},
    {'id': 'm4', 'home': 'Arsenal', 'away': 'Fulham', 'status': 'FT', 'home_score': 1,
     'away_score': 0, 'kickoff': '2025-02-01T18:00:00Z', 'league': 'Premier League',
     'source': 'espn', 'demo': False, 'events': []},
]


class EngineStoreTests(unittest.TestCase):
    def setUp(self):
        self.engine = make_engine(FakeClock(), [], store_matches=lambda: list(STORE))

    def test_domain_filters(self):
        self.assertEqual([m['id'] for m in self.engine.results()['items']], ['m1', 'm4'])
        self.assertEqual([m['id'] for m in self.engine.fixtures()['items']], ['m2'])
        self.assertEqual([m['id'] for m in self.engine.live_scores()['items']], ['m3'])

    def test_historical_season_window_and_league_filter(self):
        hist = self.engine.historical('2024-25')
        self.assertEqual([m['id'] for m in hist['items']], ['m1', 'm4'])
        self.assertEqual(self.engine.historical('2024-25', 'La Liga')['items'], [])
        self.assertEqual(season_window('2024-25'), ('2024-08-01T00:00:00Z', '2025-07-31T23:59:59Z'))
        self.assertEqual(season_window('2025'), ('2025-01-01T00:00:00Z', '2025-12-31T23:59:59Z'))

    def test_provenance_sources_in_envelope(self):
        result = self.engine.results()
        self.assertEqual(result['sources'], ['espn', 'football-json'])
        self.assertEqual(result['count'], 2)


class FootballJsonParsingTests(unittest.TestCase):
    def test_en1_real_payload(self):
        records = football_json.parse_matches(fixture('football_json_en1_2024-25.json'), '2024-25', 'en.1')
        self.assertEqual(len(records), 4)
        first = records[0]
        self.assertEqual((first['home'], first['away']), ('Manchester United', 'Fulham'))
        self.assertEqual((first['home_score'], first['away_score']), (1, 0))
        self.assertEqual(first['status'], 'FT')
        self.assertEqual(first['kickoff'], '2024-08-16T20:00:00Z')
        self.assertEqual(first['league'], 'Premier League')
        self.assertEqual(first['source'], 'football-json')
        self.assertFalse(first['demo'])

    def test_serie_a_bare_list_score_variant(self):
        records = football_json.parse_matches(fixture('football_json_it1_2025-26.json'), '2025-26', 'it.1')
        self.assertEqual(len(records), 3)
        self.assertTrue(all(r['status'] == 'FT' for r in records))
        self.assertEqual((records[0]['home_score'], records[0]['away_score']), (0, 0))
        self.assertEqual(records[0]['home'], 'Genoa')  # alias map: Genoa CFC -> Genoa

    def test_unplayed_match_has_no_fabricated_score(self):
        records = football_json.parse_matches(fixture('football_json_fr1_2025-26.json'), '2025-26', 'fr.1')
        unplayed = next(r for r in records if r['status'] == 'NS')
        self.assertIsNone(unplayed['home_score']); self.assertIsNone(unplayed['away_score'])

    def test_bayern_alias_and_stable_id(self):
        records = football_json.parse_matches(fixture('football_json_de1_2025-26.json'), '2025-26', 'de.1')
        bayern = next(r for r in records if 'Bayern' in r['home'])
        self.assertEqual(bayern['home'], 'Bayern Munich')  # FC Bayern München -> platform name
        self.assertEqual((bayern['home_score'], bayern['away_score']), (6, 0))
        again = football_json.parse_matches(fixture('football_json_de1_2025-26.json'), '2025-26', 'de.1')
        self.assertEqual([r['id'] for r in records], [r['id'] for r in again])


class FootballJsonDedupTests(unittest.TestCase):
    def setUp(self):
        from integration.api.db import PrimaryStore
        from integration.sync.multi_provider import upsert_records
        self.upsert_records = upsert_records
        self.path = Path('/tmp') / 'kooora-phase2-fj.db'
        self.path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())

    def _count(self):
        with self.store.connect() as c:
            return c.execute('SELECT COUNT(*) FROM matches').fetchone()[0]

    def test_import_is_fully_idempotent(self):
        records = football_json.parse_matches(fixture('football_json_en1_2024-25.json'), '2024-25', 'en.1')
        first = self.upsert_records(self.store.connect, server.save_match, records, 'football-json')
        self.assertEqual(first['inserted'], 4)
        second = self.upsert_records(self.store.connect, server.save_match, records, 'football-json')
        self.assertEqual(second['inserted'], 0)
        self.assertEqual(second['merged'], 0)
        self.assertEqual(second['unchanged'], 4)
        self.assertEqual(self._count(), 4)

    def test_merges_into_existing_espn_record(self):
        espn_bayern = {'id': 'espn-401888888', 'home': 'Bayern Munich', 'away': 'RB Leipzig',
                       'home_score': 6, 'away_score': 0, 'status': 'FT', 'minute': 90,
                       'kickoff': '2025-08-22T18:30:00Z', 'league': 'Bundesliga',
                       'country': 'Germany', 'source': 'espn', 'demo': False, 'events': []}
        with self.store.connect() as c:
            server.save_match(c, espn_bayern, 'espn')
        records = football_json.parse_matches(fixture('football_json_de1_2025-26.json'), '2025-26', 'de.1')
        report = self.upsert_records(self.store.connect, server.save_match, records, 'football-json')
        self.assertEqual(report['merged'], 1)     # Bayern/Leipzig merges, no duplicate
        self.assertEqual(report['inserted'], 1)   # the other Bundesliga match is new
        self.assertEqual(self._count(), 2)
        with self.store.connect() as c:
            payload = json.loads(c.execute("SELECT payload FROM matches WHERE id='espn-401888888'").fetchone()['payload'])
        self.assertIn('football-json', payload['sources'])

    def test_validate_script_reports_zero_duplicates(self):
        records = football_json.parse_matches(fixture('football_json_en1_2024-25.json'), '2024-25', 'en.1')
        self.upsert_records(self.store.connect, server.save_match, records, 'football-json')
        proc = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'validate_data.py'),
                               '--database', str(self.path)],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report['duplicate_keys'], 0)
        self.assertEqual(report['matches_missing_provenance'], 0)


class FootballDataSkeletonTests(unittest.TestCase):
    def test_disabled_without_token_and_zero_network(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('FOOTBALL_DATA_TOKEN', None)
            self.assertFalse(football_data.enabled())
            with mock.patch.object(urllib.request, 'urlopen',
                                   side_effect=AssertionError('network must not be touched')):
                with self.assertRaises(football_data.FootballDataError):
                    football_data.fetch_matches('PL')
                with self.assertRaises(football_data.FootballDataError):
                    football_data.fetch_standings('PL')

    def test_parse_matches_v4_schema(self):
        records = football_data.parse_matches(fixture('football_data_pl_matches.json'), 'PL')
        self.assertEqual(len(records), 2)
        finished, scheduled = records
        self.assertEqual((finished['home'], finished['away']), ('Arsenal FC', 'Chelsea FC'))
        self.assertEqual((finished['home_score'], finished['away_score']), (2, 0))
        self.assertEqual(finished['status'], 'FT')
        self.assertEqual(finished['league'], 'Premier League')
        self.assertEqual(scheduled['status'], 'NS')
        self.assertIsNone(scheduled['home_score'])

    def test_parse_standings_total_only_and_teams(self):
        rows = football_data.parse_standings(fixture('football_data_pl_standings.json'), 'PL')
        self.assertEqual(len(rows), 2)  # the HOME split table is excluded
        self.assertEqual(rows[0]['team'], 'Arsenal FC')
        self.assertEqual(rows[0]['points'], 28)
        teams = football_data.parse_teams(fixture('football_data_pl_teams.json'), 'PL')
        self.assertEqual([t['name'] for t in teams], ['Arsenal FC', 'Chelsea FC'])
        self.assertEqual(teams[0]['venue'], 'Emirates Stadium')

    def test_sync_script_is_a_disabled_noop_without_token(self):
        env = {k: v for k, v in os.environ.items() if k != 'FOOTBALL_DATA_TOKEN'}
        proc = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'sync_football_data.py')],
                              capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('"status": "disabled"', proc.stdout)


class RegistryPhase2Tests(unittest.TestCase):
    def test_new_providers_registered(self):
        self.assertIn('historical_results', REGISTRY['football-json'].domains)
        self.assertEqual(providers_for('historical_results'), ['football-json'])
        self.assertTrue(REGISTRY['football-data'].requires_key)
        self.assertIn('football-data', providers_for('standings'))

    def test_live_providers_outrank_archive_for_scores(self):
        self.assertLess(provider_rank('home_score', 'espn'),
                        provider_rank('home_score', 'football-json'))
        self.assertLess(provider_rank('home_score', 'openligadb'),
                        provider_rank('home_score', 'football-json'))
        self.assertEqual(FIELD_PRIORITY['home_score'][0], 'espn')


if __name__ == '__main__':
    unittest.main()
