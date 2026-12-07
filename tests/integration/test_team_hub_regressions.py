"""Club-hub regression tests for the 2026-11-29 live Postgres failures.

Two defects, both reproduced locally against real PostgreSQL 16
(both backends = postgres) before being fixed:

1. Empty squads at scale. ``CanonicalStore.search_entities`` is a
   public catalogue search: it clamps each page to 100 rows ordered
   by display_name. ``_canonical_players`` asked for ``limit=500``
   and filtered that single alphabetical window by club, so once the
   canonical store held more than 100 players, every club whose
   players sort past the window returned an empty squad (live: the
   Inter hub said "No stored squad data" with ~1,100 entities
   stored and its roster records present). The hub now pages through
   the whole player catalogue.

2. Handler crash on a one-sided finished score. A stored match can
   carry a finished status with one side's score missing (provider
   records are saved score-by-score). ``build_team_hub`` guarded only
   ``home_score is not None`` and then compared ``gf > ga`` —
   ``TypeError: '>' not supported between 'int' and 'NoneType'``
   escaped the handler, so the connection dropped with zero bytes
   (live: Arsenal hub). A result now requires BOTH scores; a
   one-sided record is listed with the fixtures and contributes no
   W/D/L or goals.

3. Hub ~104s on Supabase (audit cycle 245, 2026-12-06). The
   defect-1 paging fix (31 ``search_entities`` pages for 3,095
   players) was cheap on SQLite but ruinous on Supabase: every
   page opens a fresh psycopg connection to the Tokyo pooler
   (~3s of TCP+TLS+SCRAM each), so one hub cost ~104s — four
   live hubs measured 103.9–105.0s, uniformly, regardless of
   squad size. ``_canonical_players`` now reads the whole
   catalogue with ``CanonicalStore.list_all_entities``: one
   connection, one unpaged SELECT, same rows, same club filter.
"""
import os, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('DATABASE_PATH', str(Path('/tmp') / 'kooora-hubregr-shared.db'))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(Path('/tmp') / 'kooora-hubregr-shared-canonical.db'))
sys.path.insert(0, str(ROOT)); sys.path.append(str(ROOT / 'services' / 'api'))

import server
from services.api.team_hub import build_team_hub


def _match(mid, home, away, hs, as_, kickoff, status='FT', minute=90):
    return {'id': mid, 'home': home, 'away': away, 'home_score': hs,
            'away_score': as_, 'status': status, 'minute': minute,
            'kickoff': kickoff, 'league': 'Serie A', 'country': 'Italy',
            'source': 'espn', 'demo': False, 'events': []}


class HubRegressionTests(unittest.TestCase):
    def setUp(self):
        from services.api.db import PrimaryStore
        from services.api.persistence import CanonicalStore
        self.primary_path = Path('/tmp') / 'kooora-hubregr.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubregr-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        self.canonical = CanonicalStore(self.canonical_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())

    def test_squad_found_beyond_search_window(self):
        with self.store.connect() as c:
            server.save_match(c, _match('m-inter-1', 'Inter', 'Torino', 2, 0,
                                        '2026-11-21T19:45:00Z'), 'espn')
        # 150 filler players from another club; their names sort first,
        # so a single 100-row search window contains ONLY fillers.
        for i in range(150):
            self.canonical.ensure_entity(
                'player', f'Aaa Filler {i:03d}',
                {'team': 'Filler FC', 'position': 'Midfielder',
                 'source': 'thesportsdb'},
                entity_id=f'player:filler:{i:03d}')
        # The club's own roster records, sorting past the window.
        for j, name in enumerate(('Lautaro Martinez', 'Marcus Thuram',
                                  'Yann Sommer')):
            self.canonical.ensure_entity(
                'player', name,
                {'team': 'Inter', 'position': 'Forward',
                 'source': 'thesportsdb'},
                entity_id=f'player:thesportsdb:77{j}')
        hub = build_team_hub(self.store.connect, self.canonical_path,
                             'team:inter')
        self.assertIsNotNone(hub)
        names = [p['name'] for p in hub['squad']]
        self.assertEqual(sorted(names), ['Lautaro Martinez', 'Marcus Thuram',
                                         'Yann Sommer'])
        self.assertIsNone(hub['squad_note'])

    def test_canonical_players_open_one_connection_at_scale(self):
        # Audit cycle 245 (2026-12-06): the defect-1 paging loop
        # (one search_entities page per 100 players) cost ~31 fresh
        # pooler connections and ~104s per hub on Supabase. The
        # catalogue read must happen in ONE connection now — and the
        # club filter must still find players sorting past the first
        # 100 rows (the defect-1 lesson, kept).
        from contextlib import contextmanager
        from unittest import mock
        from services.api.persistence import CanonicalStore
        from services.api.team_hub import _canonical_players
        for i in range(350):
            self.canonical.ensure_entity(
                'player', f'Aaa Filler {i:03d}',
                {'team': 'Filler FC', 'position': 'Midfielder',
                 'source': 'thesportsdb'},
                entity_id=f'player:filler:{i:03d}')
        for j, name in enumerate(('Lautaro Martinez', 'Marcus Thuram',
                                  'Yann Sommer')):
            self.canonical.ensure_entity(
                'player', name,
                {'team': 'Inter', 'position': 'Forward',
                 'source': 'thesportsdb'},
                entity_id=f'player:thesportsdb:88{j}')
        orig_connect = CanonicalStore._connect
        calls = []

        @contextmanager
        def counting_connect(self):
            calls.append(1)
            with orig_connect(self) as db:
                yield db

        with mock.patch.object(CanonicalStore, '_connect',
                               counting_connect):
            players = _canonical_players(self.canonical_path, {'inter'})
        # 353 players would have needed 4 page connections under the
        # old loop (5 counting the sqlite construction open below);
        # the single unpaged read needs exactly 1 read connection.
        # The second counted open is CanonicalStore.__init__ running
        # the sqlite schema script — on postgres that init is a
        # once-per-process guarded DDL pass, not a per-request open,
        # so the live hub pays 1 connection for this read.
        self.assertEqual(len(calls), 2)
        self.assertEqual(sorted(p['name'] for p in players),
                         ['Lautaro Martinez', 'Marcus Thuram',
                          'Yann Sommer'])

    def test_one_sided_finished_score_does_not_crash(self):
        with self.store.connect() as c:
            # Finished, but the away score was never stored.
            server.save_match(c, _match('m-ars-1', 'Arsenal', 'Chelsea', 2,
                                        None, '2026-11-01T15:00:00Z',
                                        ), 'espn')
            # A complete finished match as the control.
            server.save_match(c, _match('m-ars-2', 'Arsenal', 'Chelsea', 3,
                                        1, '2026-11-08T15:00:00Z'), 'espn')
        hub = build_team_hub(self.store.connect, self.canonical_path,
                             'team:arsenal')
        self.assertIsNotNone(hub)
        # Only the complete match counts; the one-sided record is
        # listed (with the fixtures) but contributes nothing.
        self.assertEqual(hub['stats']['played'], 1)
        self.assertEqual(hub['stats']['won'], 1)
        self.assertEqual(hub['stats']['goals_for'], 3)
        listed = [r['id'] for r in hub['results']] + \
                 [r['id'] for r in hub['fixtures']]
        self.assertIn('m-ars-1', listed)
        self.assertIn('m-ars-2', [r['id'] for r in hub['results']])

    def test_diacritic_spelling_variants_merge_into_one_squad_slot(self):
        # Live 2026-12-06 (audit cycle 250): Bayern's hub listed the
        # same player twice — 'Aleksandar Pavlovic' and 'Aleksandar
        # Pavlović', 'Hiroki Ito' and 'Hiroki Itō' — because the squad
        # merge keyed on the exact casefolded spelling, while ESPN
        # lineups drop diacritics and TheSportsDB keeps them. Two
        # spellings of one person are one slot; a genuinely different
        # player is untouched.
        with self.store.connect() as c:
            server.save_match(c, _match('m-bay-1', 'Bayern Munich',
                                        'Borussia Dortmund', 2, 1,
                                        '2026-11-22T17:30:00Z'), 'espn')
        for j, name in enumerate(('Aleksandar Pavlovic',
                                  'Aleksandar Pavlović', 'Harry Kane')):
            self.canonical.ensure_entity(
                'player', name,
                {'team': 'Bayern Munich', 'position': 'Midfielder',
                 'source': 'thesportsdb'},
                entity_id=f'player:thesportsdb:99{j}')
        hub = build_team_hub(self.store.connect, self.canonical_path,
                             'team:bayern-munich')
        self.assertIsNotNone(hub)
        from services.api.team_hub import _name_key
        names = [p['name'] for p in hub['squad']]
        self.assertEqual(len(names), 2)
        self.assertEqual(
            sum(1 for n in names
                if _name_key(n) == 'aleksandar pavlovic'), 1)
        self.assertIn('Harry Kane', names)

    def test_lineup_spelling_variants_merge_with_summed_appearances(self):
        # Same fold, lineup side: ESPN spells the player without the
        # macron in one fixture and with it in another; the hub must
        # show one slot with both appearances, not two players.
        from services.api.team_hub import _squad_from_lineups
        rows = [
            {'payload': {'team': 'Bayern Munich', 'fixture_id': 'm-bay-1',
                         'players': [{'name': 'Hiroki Ito', 'starter': True,
                                      'position': 'Defender'}]}},
            {'payload': {'team': 'Bayern Munich', 'fixture_id': 'm-bay-2',
                         'players': [{'name': 'Hiroki Itō', 'starter': True,
                                      'position': 'Defender'}]}},
        ]
        matches = {'m-bay-1': {'kickoff': '2026-11-22T17:30:00Z'},
                   'm-bay-2': {'kickoff': '2026-11-29T17:30:00Z'}}
        squad = _squad_from_lineups(self.canonical_path,
                                    {'bayern munich'}, matches,
                                    lineup_rows=rows)
        self.assertEqual(len(squad), 1)
        self.assertEqual(squad[0]['appearances'], 2)
        self.assertIn(squad[0]['name'], ('Hiroki Ito', 'Hiroki Itō'))

    def test_short_form_full_name_variants_merge_into_one_squad_slot(self):
        # Live 2026-12-06 (audit cycle 261): Dortmund's hub listed
        # the same player twice — 'Enzo De Pina Duarte Dos Santos'
        # (ESPN lineups, #44, 0 appearances) and 'Enzo dos Santos'
        # (TheSportsDB, DOB 2009-01-28, Luxembourg). One player: the
        # full legal name vs its short form. The hub must show one
        # slot, enriched with the roster's bio fields; a genuinely
        # different player is untouched.
        with self.store.connect() as c:
            server.save_match(c, _match('m-bvb-1', 'Borussia Dortmund',
                                        'Bayern Munich', 2, 1,
                                        '2026-11-22T17:30:00Z'), 'espn')
        self.canonical.record_source(
            'espn', 'lineup', 'm-bvb-1:borussia-dortmund',
            {'team': 'Borussia Dortmund', 'fixture_id': 'm-bvb-1',
             'players': [{'name': 'Enzo De Pina Duarte Dos Santos',
                          'starter': False, 'position': 'SUB',
                          'number': '44'}]})
        self.canonical.ensure_entity(
            'player', 'Enzo dos Santos',
            {'team': 'Borussia Dortmund', 'position': 'Midfielder',
             'nationality': 'Luxembourg',
             'date_of_birth': '2009-01-28', 'source': 'thesportsdb'},
            entity_id='player:thesportsdb:34438982')
        self.canonical.ensure_entity(
            'player', 'Jobe Bellingham',
            {'team': 'Borussia Dortmund', 'position': 'Midfielder',
             'source': 'thesportsdb'},
            entity_id='player:thesportsdb:34438983')
        hub = build_team_hub(self.store.connect, self.canonical_path,
                             'team:borussia-dortmund')
        self.assertIsNotNone(hub)
        names = [p['name'] for p in hub['squad']]
        self.assertEqual(len(names), 2)
        enzo = next(p for p in hub['squad'] if 'Enzo' in p['name'])
        self.assertEqual(enzo['name'], 'Enzo De Pina Duarte Dos Santos')
        self.assertEqual(enzo.get('number'), '44')
        self.assertEqual(enzo.get('date_of_birth'), '2009-01-28')
        self.assertEqual(enzo.get('nationality'), 'Luxembourg')
        self.assertIn('Jobe Bellingham', names)

    def test_lineup_short_form_variants_merge_with_summed_appearances(self):
        # Same short-vs-full rule, lineup side: ESPN spells the
        # player in full in one fixture and short in another; one
        # slot with both appearances, not two players.
        from services.api.team_hub import _squad_from_lineups
        rows = [
            {'payload': {'team': 'Borussia Dortmund', 'fixture_id': 'm-bvb-1',
                         'players': [{'name': 'Enzo De Pina Duarte Dos Santos',
                                      'starter': True, 'position': 'Midfielder'}]}},
            {'payload': {'team': 'Borussia Dortmund', 'fixture_id': 'm-bvb-2',
                         'players': [{'name': 'Enzo dos Santos',
                                      'starter': True, 'position': 'Midfielder'}]}},
        ]
        matches = {'m-bvb-1': {'kickoff': '2026-11-22T17:30:00Z'},
                   'm-bvb-2': {'kickoff': '2026-11-29T17:30:00Z'}}
        squad = _squad_from_lineups(self.canonical_path,
                                    {'borussia dortmund'}, matches,
                                    lineup_rows=rows)
        self.assertEqual(len(squad), 1)
        self.assertEqual(squad[0]['appearances'], 2)
        self.assertIn(squad[0]['name'], ('Enzo De Pina Duarte Dos Santos',
                                         'Enzo dos Santos'))

    def test_short_form_duplicate_guard_refuses_different_birth_dates(self):
        # The DOB guard: two entries with the same short/full names
        # but different birth dates are two people, never merged.
        from services.api.team_hub import _short_form_duplicate
        full = {'name': 'Enzo De Pina Duarte Dos Santos',
                'date_of_birth': '2009-01-28'}
        short = {'name': 'Enzo dos Santos',
                 'date_of_birth': '2009-01-28'}
        self.assertTrue(_short_form_duplicate(full, short))
        self.assertTrue(_short_form_duplicate(short, full))
        other_dob = dict(short, date_of_birth='1990-05-05')
        self.assertFalse(_short_form_duplicate(full, other_dob))
        other_last = {'name': 'Enzo Fernández',
                      'date_of_birth': '2009-01-28'}
        self.assertFalse(_short_form_duplicate(full, other_last))
        other_first = {'name': 'Diego dos Santos',
                       'date_of_birth': '2009-01-28'}
        self.assertFalse(_short_form_duplicate(full, other_first))
        # Same-length names are a different class (transliteration);
        # the subset rule does not touch them.
        same_len = {'name': 'Enzo Duarte Santos'}
        self.assertFalse(_short_form_duplicate(short, same_len))

    def test_short_form_duplicate_mononym_merges_first_last_only(self):
        # Live 2026-12-07 (audit cycle 290): a mononym is the same
        # short-vs-full class as cycle 261, but the old rule refused
        # it — 'Estêvão' (Chelsea #41) vs 'Estêvão Willian'
        # (DOB 2007-04-24) and 'Fermín' (DOB 2003-05-11) vs
        # 'Fermín López' (Barcelona #7) each showed as two slots.
        from services.api.team_hub import _short_form_duplicate
        estevao = {'name': 'Estêvão', 'number': '41',
                   'date_of_birth': '2007-04-24'}
        estevao_full = {'name': 'Estêvão Willian',
                        'date_of_birth': '2007-04-24'}
        self.assertTrue(_short_form_duplicate(estevao, estevao_full))
        self.assertTrue(_short_form_duplicate(estevao_full, estevao))
        fermin = {'name': 'Fermín', 'date_of_birth': '2003-05-11'}
        fermin_full = {'name': 'Fermín López', 'number': '7'}
        self.assertTrue(_short_form_duplicate(fermin, fermin_full))
        self.assertTrue(_short_form_duplicate(fermin_full, fermin))
        # Guards: different DOB, or both numbered differently, refuse.
        other_dob = dict(estevao_full, date_of_birth='2000-01-01')
        self.assertFalse(_short_form_duplicate(estevao, other_dob))
        other_num = dict(estevao_full, number='10')
        self.assertFalse(_short_form_duplicate(estevao, other_num))
        # A mononym cannot swallow a longer legal name, nor match a
        # different first token.
        long_name = {'name': 'Enzo De Pina Duarte Dos Santos'}
        self.assertFalse(_short_form_duplicate(
            {'name': 'Enzo'}, long_name))
        self.assertFalse(_short_form_duplicate(
            estevao, {'name': 'Fermín López'}))

    def test_mononym_full_name_variants_merge_into_one_squad_slot(self):
        # Live 2026-12-07 (audit cycle 290), Chelsea: the lineups
        # carry 'Estêvão' (#41, 1 appearance) and the roster carries
        # 'Estêvão Willian' (DOB 2007-04-24, Brazil). One player:
        # one slot, kept under the lineup name, enriched with the
        # roster's bio fields; a genuinely different player is
        # untouched.
        with self.store.connect() as c:
            server.save_match(c, _match('m-che-1', 'Chelsea',
                                        'Liverpool', 2, 1,
                                        '2026-11-22T17:30:00Z'), 'espn')
        self.canonical.record_source(
            'espn', 'lineup', 'm-che-1:chelsea',
            {'team': 'Chelsea', 'fixture_id': 'm-che-1',
             'players': [{'name': 'Estêvão',
                          'starter': False, 'position': 'SUB',
                          'number': '41'}]})
        self.canonical.ensure_entity(
            'player', 'Estêvão Willian',
            {'team': 'Chelsea', 'position': 'Right Winger',
             'nationality': 'Brazil',
             'date_of_birth': '2007-04-24', 'source': 'thesportsdb'},
            entity_id='player:thesportsdb:34232908')
        self.canonical.ensure_entity(
            'player', 'Cole Palmer',
            {'team': 'Chelsea', 'position': 'Midfielder',
             'source': 'thesportsdb'},
            entity_id='player:thesportsdb:34232909')
        hub = build_team_hub(self.store.connect, self.canonical_path,
                             'team:chelsea')
        self.assertIsNotNone(hub)
        names = [p['name'] for p in hub['squad']]
        self.assertEqual(len(names), 2)
        estevao = next(p for p in hub['squad'] if 'Est' in p['name'])
        self.assertEqual(estevao['name'], 'Estêvão')
        self.assertEqual(estevao.get('number'), '41')
        self.assertEqual(estevao.get('date_of_birth'), '2007-04-24')
        self.assertEqual(estevao.get('nationality'), 'Brazil')
        self.assertIn('Cole Palmer', names)

    def test_stale_not_started_fixture_is_not_listed_as_upcoming(self):
        # Live 2026-12-05 (audit cycle 211): every Serie A / La Liga
        # hub listed its 2024-25 final-day match (2025-05-23/24/25,
        # status NS, no scores) as the first "upcoming" fixture. A
        # not-started record whose kickoff passed long ago is a stale
        # import, not a fixture; a genuine upcoming fixture and a live
        # match (kickoff legitimately in the past) must still list.
        from datetime import datetime, timezone
        now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc).timestamp()
        with self.store.connect() as c:
            # Stale: final day of 2024-25, never resulted.
            server.save_match(c, _match('m-ars-stale', 'Arsenal', 'Chelsea',
                                        None, None, '2025-05-25T15:00:00Z',
                                        status='NS', minute=None), 'espn')
            # Genuine upcoming fixture.
            server.save_match(c, _match('m-ars-next', 'Arsenal', 'Chelsea',
                                        None, None, '2026-12-12T15:00:00Z',
                                        status='NS', minute=None), 'espn')
            # Live right now: kickoff in the past, still a fixture.
            server.save_match(c, _match('m-ars-live', 'Arsenal', 'Chelsea',
                                        1, 0, '2026-12-05T11:00:00Z',
                                        status='1H', minute=45), 'espn')
            # Finished control.
            server.save_match(c, _match('m-ars-done', 'Arsenal', 'Chelsea',
                                        2, 0, '2026-11-28T15:00:00Z'), 'espn')
        hub = build_team_hub(self.store.connect, self.canonical_path,
                             'team:arsenal', now=now)
        self.assertIsNotNone(hub)
        fixture_ids = [r['id'] for r in hub['fixtures']]
        self.assertNotIn('m-ars-stale', fixture_ids)
        self.assertIn('m-ars-next', fixture_ids)
        self.assertIn('m-ars-live', fixture_ids)
        self.assertIn('m-ars-done', [r['id'] for r in hub['results']])


if __name__ == '__main__':
    unittest.main()
