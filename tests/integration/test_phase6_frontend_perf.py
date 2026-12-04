"""Phase 6: frontend + performance.

1. The /api/teams and /api/leagues slowness (Phase 1 audit §A.6:
   2.30 s / 2.06 s warm on the free tier) came from re-deriving both
   lists by parsing every stored match payload per request. They are
   now engine catalogue indexes: indexed SQL reads (server._teams_index
   / _leagues_index) cached under the team_metadata domain (24 h) with
   stale-while-revalidate, invalidated when new results land. These
   tests pin the caching contract with fakes and the SQL equivalence
   against the payload-derived semantics on a real store.
2. Frontend contracts: freshness surfacing (updated_at/stale), the
   shared error-state + retry wiring, per-section skeletons, the Elo /
   model-comparison surface, and the home section order
   (matches -> leagues -> news -> calendar -> directory).
"""
import os, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('DATABASE_PATH', str(Path('/tmp') / 'kooora-phase6-test.db'))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(Path('/tmp') / 'kooora-phase6-canonical-test.db'))
sys.path.insert(0, str(ROOT)); sys.path.append(str(ROOT / 'services' / 'api'))

from services.api.engine import FreeSportsDataEngine


class FakeClock:
    def __init__(self, start=1_000_000.0): self.now = start
    def __call__(self): return self.now
    def advance(self, seconds): self.now += seconds


class EngineCatalogueIndexTests(unittest.TestCase):
    def make_engine(self, clock, spawned):
        calls = {'teams': 0, 'leagues': 0}

        def teams():
            calls['teams'] += 1
            return ['Arsenal', 'Chelsea']

        def leagues():
            calls['leagues'] += 1
            return [{'name': 'Premier League', 'country': 'England'}]

        engine = FreeSportsDataEngine(
            teams_fetcher=teams, leagues_fetcher=leagues,
            clock=clock, spawn=spawned.append, sleep=lambda s: None)
        return engine, calls

    def test_first_call_builds_then_cache_serves(self):
        clock, spawned = FakeClock(), []
        engine, calls = self.make_engine(clock, spawned)
        first = engine.teams()
        self.assertEqual(first['items'], ['Arsenal', 'Chelsea'])
        self.assertEqual(first['source'], 'store')
        self.assertFalse(first['stale'])
        self.assertIsNotNone(first['updated_at'])
        second = engine.teams()
        self.assertEqual(second['items'], first['items'])
        self.assertEqual(calls['teams'], 1, 'second call inside the 24 h TTL must not rebuild')
        leagues = engine.leagues()
        self.assertEqual(leagues['items'], [{'name': 'Premier League', 'country': 'England'}])
        self.assertEqual(calls['leagues'], 1)

    def test_stale_entry_served_labelled_and_rebuilt_in_background(self):
        clock, spawned = FakeClock(), []
        engine, calls = self.make_engine(clock, spawned)
        engine.teams()
        clock.advance(86400 + 1)  # past the team_metadata freshness window
        stale = engine.teams()
        self.assertTrue(stale['stale'], 'entry past 24 h must be labelled stale')
        self.assertEqual(stale['items'], ['Arsenal', 'Chelsea'])
        self.assertEqual(len(spawned), 1, 'exactly one background rebuild is spawned')
        spawned[0]()  # run the rebuild synchronously
        self.assertEqual(calls['teams'], 2)
        fresh = engine.teams()
        self.assertFalse(fresh['stale'])

    def test_note_results_changed_invalidates_indexes(self):
        clock, spawned = FakeClock(), []
        engine, calls = self.make_engine(clock, spawned)
        engine.teams(); engine.leagues()
        engine.note_results_changed()
        engine.teams(); engine.leagues()
        self.assertEqual(calls['teams'], 2, 'new results must invalidate the teams index')
        self.assertEqual(calls['leagues'], 2, 'new results must invalidate the leagues index')

    def test_missing_fetcher_raises(self):
        engine = FreeSportsDataEngine(clock=FakeClock(), sleep=lambda s: None)
        with self.assertRaises(RuntimeError):
            engine.teams()


class ServerIndexBuilderTests(unittest.TestCase):
    """The SQL builders must return exactly what the old payload scan
    derived: distinct home/away names, and distinct (league, country)
    pairs, both sorted the same way."""

    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        server.init_db()
        fixture = {'id': 'phase6-001', 'league': 'Phase Six League',
                   'country': 'Nowhereland', 'home': 'Zulu FC', 'away': 'Alpha FC',
                   'home_score': 1, 'away_score': 0, 'status': 'FT', 'minute': 90,
                   'kickoff': '2026-11-01T20:00:00Z', 'demo': False, 'events': []}
        with server.connect() as c:
            server.save_match(c, fixture, 'espn')

    def test_teams_index_matches_payload_semantics(self):
        server = self.server
        with server.connect() as c:
            import json
            payloads = [json.loads(r['payload']) for r in c.execute('SELECT payload FROM matches')]
        expected = sorted(x for x in ({m.get('home') for m in payloads} | {m.get('away') for m in payloads}) if x)
        self.assertEqual(server._teams_index(), expected)
        self.assertIn('Zulu FC', server._teams_index())

    def test_leagues_index_matches_payload_semantics(self):
        server = self.server
        import json
        with server.connect() as c:
            payloads = [json.loads(r['payload']) for r in c.execute('SELECT payload FROM matches')]
        expected = [{'name': n, 'country': co} for n, co in
                    sorted({(m.get('league', ''), m.get('country', '')) for m in payloads})]
        self.assertEqual(server._leagues_index(), expected)

    def test_engine_wired_with_index_fetchers(self):
        self.assertIs(self.server.ENGINE._teams_fetcher, self.server._teams_index)
        self.assertIs(self.server.ENGINE._leagues_fetcher, self.server._leagues_index)


class FrontendPhase6Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (ROOT / 'apps' / 'web' / 'app.js').read_text(encoding='utf-8')
        cls.html = (ROOT / 'apps' / 'web' / 'index.html').read_text(encoding='utf-8')
        cls.css = (ROOT / 'apps' / 'web' / 'style.css').read_text(encoding='utf-8')

    def test_freshness_helpers_and_vocabulary(self):
        for needle in ('function freshnessHtml', 'updated_at', 'is-stale',
                       "updatedWord:'Last updated'", "updatedWord:'آخر تحديث'",
                       "staleWord:'Stale — refreshing in the background'",
                       "staleWord:'بيانات قديمة"):
            self.assertIn(needle, self.app)

    def test_shared_error_state_with_retry(self):
        for needle in ('function errorStateHtml', 'data-retry=', 'retryActions',
                       "retryActions.news", "retryActions.stats", "retryActions.hub",
                       "retryActions.elo", "retryActions.eval", "retryActions.match"):
            self.assertIn(needle, self.app)
        for needle in ('.error-state', '.retry-btn', '.freshness.is-stale'):
            self.assertIn(needle, self.css)

    def test_elo_surface(self):
        for needle in ('id="elo-result"', 'id="elo-load"', 'data-i="eloTitle"'):
            self.assertIn(needle, self.html)
        for needle in ('async function loadEloPanel', '/api/ratings/elo',
                       '/api/predictions/compare', 'function eloTeamLabel'):
            self.assertIn(needle, self.app)

    def test_home_section_order(self):
        positions = [self.html.index(f'<section id="{name}"')
                     for name in ('matches', 'leagues', 'news', 'calendar', 'directory')]
        self.assertEqual(positions, sorted(positions),
                         'home order must be matches -> leagues -> news -> calendar -> directory')

    def test_club_hub_shows_generation_time(self):
        # Redesign Stage 5: the club-hub renderer moved from app.js into the
        # lazy module apps/web/views/team.js (same behaviour, same payload
        # field); the needle follows the renderer.
        team_module = (ROOT / 'apps' / 'web' / 'views' / 'team.js').read_text(encoding='utf-8')
        self.assertIn('hub.generated_at', team_module)
        self.assertIn("generatedWord:'Generated'", self.app)

    def test_club_hub_metadata_only_player_is_plain_text(self):
        # Audit cycle 154: a squad member with appearances null comes
        # from the canonical roster only (TheSportsDB) and has no
        # persisted lineup/event record, so /api/players/profile errors
        # for them — rendering their name as a player-link button is a
        # dead affordance (live: Wolfsburg's whole 10-man squad, e.g.
        # Christian Eriksen). The button must be gated on a numeric
        # appearances value; null renders plain text. The gate is
        # `!= null`, not `> 0`: an events-only scorer (Füllkrug: 0
        # appearances, 11 goals) has a working profile.
        team_module = (ROOT / 'apps' / 'web' / 'views' / 'team.js').read_text(encoding='utf-8')
        self.assertIn('const nameHtml=p.appearances!=null?', team_module)
        self.assertIn('data-player-link', team_module)

    def test_news_and_standings_surface_freshness(self):
        self.assertIn('freshnessHtml(data)', self.app)
        self.assertIn('freshnessHtml(table)', self.app)


if __name__ == '__main__':
    unittest.main()
