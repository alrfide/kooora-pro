"""Club-hub identity regression tests.

Root cause covered: club identity in the primary store is keyed by
the raw display name each provider used first, and providers disagree
on spellings for the same club (ESPN Serie A 'Inter' vs ESPN UEFA
'Internazionale'; Ligue 1 'Monaco' vs UEFA 'AS Monaco'). The hub used
to resolve ONE team row and match lineup/event/canonical records by
exact name, so every record filed under a sibling spelling was
invisible — the 'Inter' hub returned an empty squad while the
'Internazionale' hub held the whole squad (verified live 2026-11-28).

The hub now treats every spelling that shares the canonical
``team_key`` as one club: matches, events, lineups and canonical
roster records are aggregated across all variant rows.
"""
import os, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('DATABASE_PATH', str(Path('/tmp') / 'kooora-hubid-shared.db'))
os.environ.setdefault('CANONICAL_DATABASE_PATH', str(Path('/tmp') / 'kooora-hubid-shared-canonical.db'))
sys.path.insert(0, str(ROOT)); sys.path.append(str(ROOT / 'services' / 'api'))

import server
from services.api.team_hub import build_team_hub


def _match(mid, home, away, hs, as_, kickoff, league='Serie A'):
    return {'id': mid, 'home': home, 'away': away, 'home_score': hs,
            'away_score': as_, 'status': 'FT', 'minute': 90,
            'kickoff': kickoff, 'league': league, 'country': 'Italy',
            'source': 'espn', 'demo': False, 'events': []}


class VariantClubHubTests(unittest.TestCase):
    def setUp(self):
        from services.api.db import PrimaryStore
        from services.api.persistence import CanonicalStore
        self.primary_path = Path('/tmp') / 'kooora-hubid.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubid-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            # One club, two stored identities: domestic + UEFA spelling.
            server.save_match(c, _match('espn-dom-1', 'Inter', 'Torino', 2, 0,
                                        '2026-11-21T19:45:00Z'), 'espn')
            server.save_match(c, _match('espn-ucl-1', 'Internazionale', 'Ajax Amsterdam',
                                        1, 1, '2026-11-25T20:00:00Z',
                                        league='UEFA Champions League'), 'espn')
            # An unrelated club whose name merely starts alike.
            server.save_match(c, _match('espn-other-1', 'Inter Miami CF', 'Orlando City',
                                        3, 1, '2026-11-22T00:30:00Z', league='MLS'), 'espn')
            # Goal event filed under the UEFA spelling.
            c.execute("INSERT INTO events VALUES('ev-ucl-1','espn-ucl-1',44,'goal','Goal','Internazionale','L. Martinez','espn')")
        canonical = CanonicalStore(self.canonical_path)
        # Lineups filed under the UEFA spelling only; the same player
        # also appears once under the domestic spelling.
        canonical.record_source('espn', 'lineup', 'espn-ucl-1:internazionale',
                                {'team': 'Internazionale', 'fixture_id': 'espn-ucl-1',
                                 'players': [{'name': 'L. Martinez', 'starter': True, 'position': 'Forward', 'number': 10},
                                             {'name': 'N. Barella', 'starter': True, 'position': 'Midfielder', 'number': 23}]})
        canonical.record_source('espn', 'lineup', 'espn-dom-1:inter',
                                {'team': 'Inter', 'fixture_id': 'espn-dom-1',
                                 'players': [{'name': 'L. Martinez', 'starter': True, 'position': 'Forward', 'number': 10}]})
        # A lineup for the look-alike club — must NOT leak into Inter.
        canonical.record_source('espn', 'lineup', 'espn-other-1:inter-miami-cf',
                                {'team': 'Inter Miami CF', 'fixture_id': 'espn-other-1',
                                 'players': [{'name': 'L. Messi', 'starter': True, 'position': 'Forward', 'number': 10}]})
        # Canonical roster record filed under the variant spelling.
        canonical.ensure_entity('player', 'H. Calhanoglu',
                                {'team': 'Internazionale', 'position': 'Midfielder',
                                 'nationality': 'Türkiye', 'source': 'thesportsdb'},
                                entity_id='player:thesportsdb:999')

    def test_hub_merges_variant_spellings(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'team:inter')
        self.assertIsNotNone(hub)
        names = [p['name'] for p in hub['squad']]
        # Squad assembled from records filed under BOTH spellings,
        # plus the canonical roster record under the variant.
        self.assertIn('L. Martinez', names)
        self.assertIn('N. Barella', names)
        self.assertIn('H. Calhanoglu', names)
        # The look-alike club's player must not leak in.
        self.assertNotIn('L. Messi', names)
        # Split appearances merged into a single slot (1 + 1).
        martinez = next(p for p in hub['squad'] if p['name'] == 'L. Martinez')
        self.assertEqual(martinez['appearances'], 2)
        # Matches and stats span both stored identities.
        self.assertEqual(hub['stats']['played'], 2)
        self.assertEqual(hub['stats']['points'], 4)
        self.assertEqual(len(hub['results']), 2)
        # Top scorers see the goal filed under the variant spelling.
        self.assertEqual(hub['top_scorers'], [{'player': 'L. Martinez', 'goals': 1}])

    def test_variant_entry_point_resolves_to_same_club(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'Internazionale')
        self.assertIsNotNone(hub)
        self.assertEqual(len(hub['squad']), 3)
        self.assertEqual(hub['stats']['played'], 2)


class TeamKeySharedVariantTests(unittest.TestCase):
    """Spellings that already share a team_key ('Monaco'/'AS Monaco')."""

    def setUp(self):
        from services.api.db import PrimaryStore
        from services.api.persistence import CanonicalStore
        self.primary_path = Path('/tmp') / 'kooora-hubid2.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubid2-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            server.save_match(c, _match('espn-l1-1', 'Monaco', 'Lille', 2, 1,
                                        '2026-11-22T20:00:00Z', league='Ligue 1'), 'espn')
            server.save_match(c, _match('espn-ucl-2', 'AS Monaco', 'Arsenal', 0, 0,
                                        '2026-11-25T20:00:00Z',
                                        league='UEFA Champions League'), 'espn')
        canonical = CanonicalStore(self.canonical_path)
        canonical.record_source('espn', 'lineup', 'espn-ucl-2:as-monaco',
                                {'team': 'AS Monaco', 'fixture_id': 'espn-ucl-2',
                                 'players': [{'name': 'A. Golovin', 'starter': True, 'position': 'Midfielder', 'number': 10}]})

    def test_domestic_hub_sees_european_lineups(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'team:monaco')
        self.assertIsNotNone(hub)
        self.assertEqual([p['name'] for p in hub['squad']], ['A. Golovin'])
        self.assertEqual(hub['stats']['played'], 2)


class HamburgerMontpellierHubTests(unittest.TestCase):
    """Variant spellings that key differently WITHOUT a name alias.

    Root cause (verified live 2026-12-01, audit cycle 92): dropping
    the generic token 'sv' leaves 'Hamburger SV' -> 'hamburger' but
    'Hamburg SV' -> 'hamburg', so the same club fragmented — the
    'Hamburger SV' hub showed an empty squad while 'Hamburg SV' held
    26 players. Likewise 'Montpellier HSC' -> 'montpellier hsc' vs
    TheSportsDB 'Montpellier' -> 'montpellier', so roster records
    filed as 'Montpellier' were invisible to the 'Montpellier HSC'
    hub. The _NAME_ALIASES entries ('hamburger' -> 'hamburg',
    'montpellier hsc' -> 'montpellier') reunite both clubs.
    """

    def setUp(self):
        from services.api.db import PrimaryStore
        from services.api.persistence import CanonicalStore
        self.primary_path = Path('/tmp') / 'kooora-hubid3.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubid3-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            # Hamburg: ESPN spelling + TheSportsDB spelling, one club.
            server.save_match(c, _match('espn-bul-1', 'Hamburger SV', 'Werder Bremen', 2, 1,
                                        '2026-11-22T14:30:00Z', league='German Bundesliga'), 'espn')
            server.save_match(c, _match('espn-bul-2', 'Hamburg', 'FC St. Pauli', 1, 1,
                                        '2026-11-29T17:30:00Z', league='German Bundesliga'), 'espn')
            # Montpellier: ESPN spelling only in the primary store.
            server.save_match(c, _match('espn-l2-1', 'Montpellier HSC', 'Lille', 0, 2,
                                        '2026-11-22T19:00:00Z', league='French Ligue 2'), 'espn')
        canonical = CanonicalStore(self.canonical_path)
        # Lineups filed under the TheSportsDB spelling of Hamburg.
        canonical.record_source('espn', 'lineup', 'espn-bul-2:hamburg',
                                {'team': 'Hamburg', 'fixture_id': 'espn-bul-2',
                                 'players': [{'name': 'F. Vieira', 'starter': True, 'position': 'Attacking Midfield', 'number': 10},
                                             {'name': 'B. Jatta', 'starter': True, 'position': 'Midfielder', 'number': 18}]})
        # Canonical roster records filed under the short spellings.
        canonical.ensure_entity('player', 'D. Heuer Fernandes',
                                {'team': 'Hamburg SV', 'position': 'Goalkeeper',
                                 'nationality': 'Germany', 'source': 'thesportsdb'},
                                entity_id='player:thesportsdb:888')
        canonical.ensure_entity('player', 'T. Savanier',
                                {'team': 'Montpellier', 'position': 'Midfielder',
                                 'nationality': 'France', 'source': 'thesportsdb'},
                                entity_id='player:thesportsdb:887')

    def test_hamburger_hub_sees_hamburg_records(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'team:hamburger-sv')
        self.assertIsNotNone(hub)
        names = [p['name'] for p in hub['squad']]
        self.assertIn('F. Vieira', names)
        self.assertIn('B. Jatta', names)
        self.assertIn('D. Heuer Fernandes', names)
        # Matches span both stored identities.
        self.assertEqual(hub['stats']['played'], 2)

    def test_montpellier_hsc_hub_sees_montpellier_roster(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'team:montpellier-hsc')
        self.assertIsNotNone(hub)
        self.assertIn('T. Savanier', [p['name'] for p in hub['squad']])
        self.assertEqual(hub['stats']['played'], 1)


class ShortFormHubTests(unittest.TestCase):
    """Short-form club slugs ('roma', 'ajax', 'dortmund', ...).

    Root cause (verified live 2026-12-03, audit cycle 103): find_team
    tried only the stored id ('team:roma' — never stored) and an exact
    name match ('roma' vs 'AS Roma'), so six big clubs 404'd on both
    /api/teams/<slug>/hub and /team/<slug>: roma, ajax, feyenoord,
    dortmund, leverkusen, porto. Their stored names carry a prefix
    ('AS Roma'), a city suffix ('Ajax Amsterdam', 'Feyenoord
    Rotterdam') or a sponsor-style prefix ('Borussia Dortmund',
    'Bayer Leverkusen') that team_key does not drop, so even the
    canonical-key comparison missed them. The fix resolves a ref
    whose canonical tokens are a subset of exactly ONE stored club's
    tokens — and refuses to guess when the short form is shared
    ('city', 'real', 'united').
    """

    def setUp(self):
        from services.api.db import PrimaryStore
        self.primary_path = Path('/tmp') / 'kooora-hubshort.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubshort-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            fixtures = [
                ('espn-sf-1', 'AS Roma', 'Torino', 'Serie A'),
                ('espn-sf-2', 'Ajax Amsterdam', 'AZ Alkmaar', 'Eredivisie'),
                ('espn-sf-3', 'Feyenoord Rotterdam', 'FC Utrecht', 'Eredivisie'),
                ('espn-sf-4', 'Borussia Dortmund', 'RB Leipzig', 'German Bundesliga'),
                ('espn-sf-5', 'Bayer Leverkusen', 'VfL Wolfsburg', 'German Bundesliga'),
                # Live store holds Leverkusen under TWO spellings as
                # separate rows ('Bayer Leverkusen' + 'Bayer 04
                # Leverkusen', same team_key) — the first fix 404'd
                # 'leverkusen' because the two-row match looked
                # ambiguous; both rows are one club.
                ('espn-sf-5b', 'Bayer 04 Leverkusen', 'Eintracht Frankfurt', 'German Bundesliga'),
                ('espn-sf-6', 'FC Porto', 'SL Benfica', 'Primeira Liga'),
                # Ambiguous short forms: each is shared by two clubs.
                ('espn-sf-7', 'Manchester City', 'Chelsea', 'Premier League'),
                ('espn-sf-8', 'Leicester City', 'Everton', 'Premier League'),
                ('espn-sf-9', 'Real Madrid', 'Sevilla', 'La Liga'),
                ('espn-sf-10', 'Real Sociedad', 'Athletic Bilbao', 'La Liga'),
                ('espn-sf-11', 'Manchester United', 'Liverpool', 'Premier League'),
                ('espn-sf-12', 'Newcastle United', 'Brighton', 'Premier League'),
                # Paris: 'Paris FC' shares the 'paris' token with PSG,
                # so bare 'paris' must stay ambiguous — while 'psg'
                # (initials of Paris Saint-Germain) resolves uniquely.
                ('espn-sf-13', 'Paris Saint-Germain', 'Marseille', 'Ligue 1'),
                ('espn-sf-14', 'Paris FC', 'Toulouse', 'Ligue 1'),
                # Cycle 176: Atlético Madrid shares the 'madrid'
                # token with Real Madrid, so bare 'madrid' must stay
                # ambiguous (like 'paris' above).
                ('espn-sf-15', 'Atlético Madrid', 'Getafe', 'La Liga'),
            ]
            for mid, home, away, league in fixtures:
                server.save_match(c, _match(mid, home, away, 2, 1,
                                            '2026-11-22T19:45:00Z', league=league),
                                  'espn')

    def test_short_forms_resolve_to_their_club(self):
        cases = [('roma', 'AS Roma'), ('ajax', 'Ajax Amsterdam'),
                 ('feyenoord', 'Feyenoord Rotterdam'),
                 ('dortmund', 'Borussia Dortmund'),
                 ('leverkusen', 'Bayer Leverkusen'),
                 ('porto', 'FC Porto')]
        for ref, expected in cases:
            with self.subTest(ref=ref):
                hub = build_team_hub(self.store.connect, self.canonical_path, ref)
                self.assertIsNotNone(hub, f'/{ref}/ hub 404')
                if ref == 'leverkusen':
                    # Either stored spelling is a valid resolution
                    # (same team_key); the hub aggregates both
                    # variants' matches.
                    self.assertIn(hub['team']['name'],
                                  ('Bayer Leverkusen', 'Bayer 04 Leverkusen'))
                    self.assertEqual(hub['stats']['played'], 2)
                else:
                    self.assertEqual(hub['team']['name'], expected)

    def test_ambiguous_short_forms_stay_unresolved(self):
        # 'city' is shared by Manchester/Leicester City, 'real' by
        # Real Madrid/Sociedad, 'united' by Manchester/Newcastle
        # United — guessing one would send users to the wrong club.
        # 'paris' is shared by Paris FC and Paris Saint-Germain.
        # 'madrid' (cycle 176) is shared by Real Madrid and
        # Atlético Madrid.
        for ref in ('city', 'real', 'united', 'paris', 'madrid'):
            with self.subTest(ref=ref):
                self.assertIsNone(build_team_hub(self.store.connect,
                                                 self.canonical_path, ref))

    def test_abbreviated_manchester_forms_resolve(self):
        # Audit cycle 145: 'man-city' and 'man-utd' (and 'man-u')
        # 404'd live on both /api/teams/<slug>/hub and /team/<slug>
        # even though the clubs' data is healthy ('manchester-city'
        # squad 22, 'manchester-united' squad 23). Neither 'man' nor
        # 'utd' is a token of the stored names, so the cycle-103
        # subset rule missed them. The resolver expands the famous
        # abbreviations ('man' -> 'manchester', 'utd'/'u' -> 'united')
        # in the ref tokens only — team_key itself is untouched, so
        # match/player de-dup identity cannot shift.
        cases = [('man-city', 'Manchester City'),
                 ('man-utd', 'Manchester United'),
                 ('man-u', 'Manchester United')]
        for ref, expected in cases:
            with self.subTest(ref=ref):
                hub = build_team_hub(self.store.connect,
                                     self.canonical_path, ref)
                self.assertIsNotNone(hub, f'/{ref}/ hub 404')
                self.assertEqual(hub['team']['name'], expected)

    def test_bare_abbreviations_stay_unresolved(self):
        # The expansion must not create new guesses: bare 'man'
        # matches both Manchester clubs, bare 'utd'/'u' match every
        # United — the one-team_key uniqueness guard still refuses.
        for ref in ('man', 'utd', 'u'):
            with self.subTest(ref=ref):
                self.assertIsNone(build_team_hub(self.store.connect,
                                                 self.canonical_path, ref))

    def test_initialism_resolves_uniquely(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'psg')
        self.assertIsNotNone(hub, '/psg/ hub 404')
        self.assertEqual(hub['team']['name'], 'Paris Saint-Germain')

    def test_exact_paths_still_win(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'team:as-roma')
        self.assertIsNotNone(hub)
        self.assertEqual(hub['team']['name'], 'AS Roma')
        hub = build_team_hub(self.store.connect, self.canonical_path, 'AS Roma')
        self.assertIsNotNone(hub)
        self.assertEqual(hub['team']['name'], 'AS Roma')
        self.assertIsNone(build_team_hub(self.store.connect,
                                         self.canonical_path, 'zzz-no-club'))


class NicknameHubTests(unittest.TestCase):
    """Famous club nicknames ('wolves', 'spurs', 'gunners', ...).

    Root cause (verified live 2026-12-04, audit cycle 168): 25 famous
    nicknames 404'd on both /api/teams/<slug>/hub and /team/<slug>
    although every club's data is healthy (legal forms 200 with real
    squads). A nickname is neither a subset of the stored name's
    tokens ('wolves' vs 'Wolverhampton Wanderers') nor the club's
    initials, so both the cycle-103 subset rule and the cycle-103
    initialism missed it. The fix expands the nickname to the club's
    canonical tokens in the REF only — never in team_key — and the
    expanded tokens go through the same subset + one-team_key guard,
    so a nickname whose expanded tokens match two clubs (or none)
    stays unresolved instead of guessing.

    Every nickname below was verified live before inclusion: the
    nickname 404'd, the legal form 200'd, and a '<legal>-fc' probe
    200'd (the probe exercises the same subset path with the exact
    expanded tokens, proving the guard passes in the live store).
    Deliberately NOT mapped: 'eagles' — it already resolves live to
    Go Ahead Eagles (Dutch club) via the subset rule, so mapping it
    to Crystal Palace would steal a working resolution.

    Cycle 176 adds three more world-famous nicknames ('barca',
    'juve', 'atleti') — same live verification (nickname 404, legal
    form 200 with a real squad, '<legal>-fc' probe 200). 'barca'
    passes the one-key guard live because Barcelona SC shares the
    'barcelona' team_key ('sc' is generic), so both Barcelonas are
    one key; 'atleti' has no live collision because Atlético Mineiro
    has no row in the live store, and the guard fails safe to 404 if
    one ever appears. 'madrid' stays deliberately unmapped — Real
    Madrid and Atlético Madrid share the token, so it is ambiguous
    like 'paris' (asserted in ShortFormHubTests).

    Cycle 177 adds eight more world-famous nicknames beyond England
    ('merengues', 'rossoneri', 'giallorossi', 'partenopei',
    'bianconeri', 'bvb', 'blaugrana', 'viola') — same live
    verification (nickname 404, legal form 200 with a real squad:
    Real Madrid 24, AC Milan 24, AS Roma 21, Napoli 19, Juventus
    23, Borussia Dortmund 25, Barcelona 23, Fiorentina 22;
    '<legal>-fc' probe 200 for each). One famous nickname is
    deliberately NOT here: 'nerazzurri' — its expanded tokens
    {'inter'} match TWO team_keys live ('inter' and 'inter miami'),
    so the subset guard refuses it (the '<legal>-fc' probe 'inter-fc'
    404s live for the same reason while 'inter' itself 200s via the
    exact-name match). It is mapped instead in _EXACT_TEAM_ALIASES
    (ExactAliasHubTests), which targets the single canonical key
    'inter' that Inter Miami can never match (it keys 'inter miami').

    Cycle 178 adds six more world-famous nicknames ('los-blancos',
    'galacticos', 'los-colchoneros', 'die-roten', 'the-old-lady',
    'la-vecchia-signora') — same live verification (nickname 404 on
    both surfaces, legal form 200 with a real squad: Real Madrid
    24/153, Atlético Madrid 24/153, Bayern Munich 27/147, Juventus
    23/152; '<legal>-fc' probe 200 for each). 'die-roten' has no live
    collision: Hannover 96 (the other 'Die Roten') keys
    'hannover 96', which shares no token with {'bayern', 'munich'},
    so the one-key guard still passes only Bayern; the guard fails
    safe to 404 if a stored club ever matches the expanded tokens
    ambiguously.

    Cycle 179 adds eleven more world-famous nicknames ('azulgrana',
    'citizens', 'schwarzgelben', 'les-parisiens', 'phoceens',
    'granata', 'neroverdi', 'toon', 'royal-blues', 'werkself',
    'ajacieden') — same live verification (nickname 404 on both
    surfaces, legal form 200 with a real squad: Barcelona 23/153,
    Manchester City 22/154, Borussia Dortmund 25/147, Paris
    Saint-Germain 20/141, Marseille 20/141, Torino 25/152,
    Sassuolo 26/115, Newcastle United 20/154, Schalke 04 20/45,
    Bayer Leverkusen 23/147, Ajax Amsterdam 23/1; '<legal>-fc'
    probe 200 for each). 'bayern' already resolves live via the
    subset rule (200), so it needs no entry. Deliberately NOT
    mapped: 'sky-blues' (Manchester City AND Coventry City share
    the nickname in real life) and 'celestes' (Manchester City AND
    Celta Vigo) — a nickname shared by two clubs in meaning must
    not be forced onto one; 'reds'/'blues'/'madrid'/'paris' stay
    unmapped for the same guard reason (asserted in
    ShortFormHubTests). Two value-shape traps caught by TDD here:
    alias VALUES are split on whitespace only, so 'paris
    saint-germain' (hyphenated) never matches — the value must be
    the team_key form 'paris saint germain'; and team_key drops
    digit-only tokens, so 'Schalke 04' keys as 'schalke' and the
    value must be 'schalke', not 'schalke 04'.
    """

    # (nickname, stored legal name) — the stored name is the exact
    # display name save_match files in the primary store.
    CASES = [('wolves', 'Wolverhampton Wanderers'),
             ('spurs', 'Tottenham Hotspur'),
             ('gunners', 'Arsenal'),
             ('toffees', 'Everton'),
             ('hammers', 'West Ham United'),
             ('magpies', 'Newcastle United'),
             ('seagulls', 'Brighton & Hove Albion'),
             ('villans', 'Aston Villa'),
             ('cottagers', 'Fulham'),
             ('bees', 'Brentford'),
             ('cherries', 'AFC Bournemouth'),
             ('foxes', 'Leicester City'),
             ('saints', 'Southampton'),
             ('tractor-boys', 'Ipswich Town'),
             ('black-cats', 'Sunderland'),
             ('peacocks', 'Leeds United'),
             ('red-devils', 'Manchester United'),
             ('clarets', 'Burnley'),
             ('hornets', 'Watford'),
             ('baggies', 'West Bromwich Albion'),
             ('blades', 'Sheffield United'),
             ('canaries', 'Norwich City'),
             ('rams', 'Derby County'),
             ('swans', 'Swansea City'),
             ('bluebirds', 'Cardiff City'),
             # Cycle 176: world-famous nicknames beyond England.
             ('barca', 'Barcelona'),
             ('juve', 'Juventus'),
             ('atleti', 'Atlético Madrid'),
             # Cycle 177: eight more world-famous nicknames beyond England.
             ('merengues', 'Real Madrid'),
             ('rossoneri', 'AC Milan'),
             ('giallorossi', 'AS Roma'),
             ('partenopei', 'Napoli'),
             ('bianconeri', 'Juventus'),
             ('bvb', 'Borussia Dortmund'),
             ('blaugrana', 'Barcelona'),
             ('viola', 'Fiorentina'),
             # Cycle 178: six more world-famous nicknames.
             ('los-blancos', 'Real Madrid'),
             ('galacticos', 'Real Madrid'),
             ('los-colchoneros', 'Atlético Madrid'),
             ('die-roten', 'Bayern Munich'),
             ('the-old-lady', 'Juventus'),
             ('la-vecchia-signora', 'Juventus'),
             # Cycle 179: eleven more world-famous nicknames.
             ('azulgrana', 'Barcelona'),
             ('citizens', 'Manchester City'),
             ('schwarzgelben', 'Borussia Dortmund'),
             ('les-parisiens', 'Paris Saint-Germain'),
             ('phoceens', 'Marseille'),
             ('granata', 'Torino'),
             ('neroverdi', 'Sassuolo'),
             ('toon', 'Newcastle United'),
             ('royal-blues', 'Schalke 04'),
             ('werkself', 'Bayer Leverkusen'),
             ('ajacieden', 'Ajax Amsterdam')]

    def setUp(self):
        from services.api.db import PrimaryStore
        self.primary_path = Path('/tmp') / 'kooora-hubnick.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubnick-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            for i, (_, legal) in enumerate(self.CASES):
                server.save_match(c, _match(f'espn-nick-{i}', legal, 'Chelsea',
                                             2, 1, '2026-11-22T19:45:00Z',
                                             league='Premier League'), 'espn')

    def test_nicknames_resolve_to_their_club(self):
        for ref, expected in self.CASES:
            with self.subTest(ref=ref):
                hub = build_team_hub(self.store.connect,
                                     self.canonical_path, ref)
                self.assertIsNotNone(hub, f'/{ref}/ hub 404')
                self.assertEqual(hub['team']['name'], expected)

    def test_nickname_without_its_club_stays_unresolved(self):
        # The alias must not fabricate a club: a store holding only
        # Arsenal must not resolve 'wolves' or 'red-devils' to
        # anything (their expanded tokens match no stored row).
        from services.api.db import PrimaryStore
        p = Path('/tmp') / 'kooora-hubnick-absent.db'
        cp = Path('/tmp') / 'kooora-hubnick-absent-canonical.db'
        p.unlink(missing_ok=True); cp.unlink(missing_ok=True)
        store = PrimaryStore(p)
        with store.connect() as c:
            c.executescript(store.schema_sql())
            server.save_match(c, _match('espn-nick-absent', 'Arsenal', 'Chelsea',
                                        2, 1, '2026-11-22T19:45:00Z',
                                        league='Premier League'), 'espn')
        for ref in ('wolves', 'red-devils', 'spurs'):
            with self.subTest(ref=ref):
                self.assertIsNone(build_team_hub(store.connect, cp, ref))

    def test_unmapped_nickname_stays_unresolved(self):
        # 'yellows' is no club's mapped nickname and matches no
        # stored token set; 'eagles' is deliberately unmapped (it
        # resolves live to Go Ahead Eagles) and must not resolve
        # here either — this store holds no Eagles row. 'reds' and
        # 'blues' (cycle 176) are shared by many clubs, so they stay
        # unmapped and unresolved like 'madrid' (ShortFormHubTests).
        for ref in ('yellows', 'eagles', 'reds', 'blues'):
            with self.subTest(ref=ref):
                self.assertIsNone(build_team_hub(self.store.connect,
                                                 self.canonical_path, ref))


class ExactAliasHubTests(unittest.TestCase):
    """Exact-alias club names ('athletic-bilbao' -> Athletic Club).

    Root cause (verified live 2026-12-04, audit cycle 175): the
    famous English name 'Athletic Bilbao' 404'd on both
    /api/teams/<slug>/hub and /team/<slug> although the club's data
    is healthy (legal form 'athletic-club' 200, squad 24, played
    153). NO existing resolver rule can reach it: 'bilbao' is a
    city token absent from the legal name 'Athletic Club', so the
    cycle-103 subset rule misses it; 'club' is a generic token
    dropped by team_key, so the only subset-reachable token set is
    {'athletic'} — shared by every Athletic (Charlton, Dover,
    Oldham, Wigan...) and refused by the one-team_key guard (the
    '<legal>-fc' probe 404s for the same reason); and it is not a
    nickname or an initialism. The fix maps the exact ref key to
    the club's canonical team_key in find_team only — team_key
    itself is untouched, so match/player de-dup identity cannot
    shift — and resolves to a stored row with that key.

    Cycle 177 adds a nickname that can ONLY live here: 'nerazzurri'
    (Inter). Its nickname-table expansion would be {'inter'}, which
    matches TWO team_keys live ('inter' and 'inter miami'), so the
    subset guard refuses it — proven live: the '<legal>-fc' probe
    'inter-fc' 404s while 'inter' itself 200s via the exact-name
    match. The exact table maps the verbatim ref key 'nerazzurri'
    to the single canonical key 'inter', which Inter Miami can
    never match (it keys 'inter miami'), so the resolution is
    unambiguous by construction and the guard test below proves
    Inter Miami still resolves distinctly.

    Cycle 184 adds the club's standard English name 'inter-milan':
    it 404'd live on both surfaces although the data is healthy
    ('inter' 200, squad 23, played 152) and every sibling common
    form resolves (ac-milan, fc-barcelona, paris-saint-germain,
    atletico-madrid, athletic-bilbao, feyenoord, eintracht-frankfurt,
    real-sociedad — all 200 the same cycle). Root cause is subtler
    than a missing token: team_key ALREADY folds 'inter milan' to
    'inter' (via _NAME_ALIASES, correct for de-dup identity), so
    find_team's subset rule sees the single token {'inter'} — which
    matches TWO keys live ('inter' and 'inter miami') and the
    one-team_key guard refuses it. Worse, in a store WITHOUT Inter
    the fall-through mis-resolved it to Inter Miami CF (proven by
    the TDD negative control on the old code). The fix is an exact
    entry keyed 'inter' — the ref_key AFTER folding, since an entry
    keyed 'inter milan' would never be consulted — and the exact
    branch is now authoritative: a missing target club resolves to
    None instead of falling through to a wrong club.
    """

    def setUp(self):
        from services.api.db import PrimaryStore
        self.primary_path = Path('/tmp') / 'kooora-hubexact.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubexact-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            server.save_match(c, _match('espn-ex-1', 'Athletic Club', 'Real Madrid', 2, 1,
                                        '2026-11-22T19:45:00Z', league='La Liga'), 'espn')
            # Other Athletics — the bare 'athletic' token must stay ambiguous.
            server.save_match(c, _match('espn-ex-2', 'Charlton Athletic', 'Dover Athletic', 1, 0,
                                        '2026-11-22T15:00:00Z', league='Championship'), 'espn')
            # Cycle 177: Inter + Inter Miami CF — 'nerazzurri' must
            # resolve to Inter although its nickname-table tokens
            # {'inter'} match both keys; Inter Miami must stay distinct.
            server.save_match(c, _match('espn-ex-3', 'Inter', 'Chelsea', 2, 0,
                                        '2026-11-23T19:45:00Z', league='Serie A'), 'espn')
            server.save_match(c, _match('espn-ex-4', 'Inter Miami CF', 'Chelsea', 3, 1,
                                        '2026-11-23T20:00:00Z', league='MLS'), 'espn')

    def test_athletic_bilbao_resolves_to_athletic_club(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'athletic-bilbao')
        self.assertIsNotNone(hub, '/athletic-bilbao/ hub 404')
        self.assertEqual(hub['team']['name'], 'Athletic Club')
        self.assertEqual(hub['stats']['played'], 1)

    def test_athletic_bilbao_without_its_club_stays_unresolved(self):
        # The alias must not fabricate a club: a store holding only
        # Charlton Athletic must not resolve 'athletic-bilbao' to
        # anything (no stored row keys 'athletic').
        from services.api.db import PrimaryStore
        p = Path('/tmp') / 'kooora-hubexact-absent.db'
        cp = Path('/tmp') / 'kooora-hubexact-absent-canonical.db'
        p.unlink(missing_ok=True); cp.unlink(missing_ok=True)
        store = PrimaryStore(p)
        with store.connect() as c:
            c.executescript(store.schema_sql())
            server.save_match(c, _match('espn-ex-absent', 'Charlton Athletic', 'Dover Athletic',
                                        1, 0, '2026-11-22T15:00:00Z', league='Championship'), 'espn')
        self.assertIsNone(build_team_hub(store.connect, cp, 'athletic-bilbao'))

    def test_bare_athletic_and_bilbao_stay_unresolved(self):
        # 'athletic' is shared by Athletic Club, Charlton Athletic
        # and Dover Athletic — the one-team_key guard still refuses.
        # 'bilbao' matches no stored token set and no initials.
        for ref in ('athletic', 'bilbao'):
            with self.subTest(ref=ref):
                self.assertIsNone(build_team_hub(self.store.connect,
                                                 self.canonical_path, ref))

    def test_legal_athletic_club_still_resolves(self):
        # The legal form resolves through the stored id
        # ('team:athletic-club') exactly as before.
        hub = build_team_hub(self.store.connect, self.canonical_path, 'athletic-club')
        self.assertIsNotNone(hub)
        self.assertEqual(hub['team']['name'], 'Athletic Club')
        self.assertEqual(hub['stats']['played'], 1)

    def test_nerazzurri_resolves_to_inter(self):
        # Cycle 177: 'nerazzurri' is Inter's world-famous nickname.
        # It cannot live in the nickname table: its expanded tokens
        # {'inter'} match two team_keys ('inter', 'inter miami'), so
        # the subset guard refuses it — the exact table maps the
        # verbatim ref to the single canonical key 'inter'.
        hub = build_team_hub(self.store.connect, self.canonical_path, 'nerazzurri')
        self.assertIsNotNone(hub, '/nerazzurri/ hub 404')
        self.assertEqual(hub['team']['name'], 'Inter')
        self.assertEqual(hub['stats']['played'], 1)

    def test_nerazzurri_without_inter_stays_unresolved(self):
        # The alias must not fabricate a club: a store holding only
        # Inter Miami CF must not resolve 'nerazzurri' to anything
        # (no stored row keys 'inter').
        from services.api.db import PrimaryStore
        p = Path('/tmp') / 'kooora-hubexact-miami.db'
        cp = Path('/tmp') / 'kooora-hubexact-miami-canonical.db'
        p.unlink(missing_ok=True); cp.unlink(missing_ok=True)
        store = PrimaryStore(p)
        with store.connect() as c:
            c.executescript(store.schema_sql())
            server.save_match(c, _match('espn-ex-miami', 'Inter Miami CF', 'Chelsea',
                                        3, 1, '2026-11-23T20:00:00Z', league='MLS'), 'espn')
        self.assertIsNone(build_team_hub(store.connect, cp, 'nerazzurri'))

    def test_inter_miami_still_distinct(self):
        # The exact alias must not steal Inter Miami: 'inter-miami'
        # still resolves through the subset rule to its own club,
        # and bare 'inter' still resolves to Inter via exact name.
        hub = build_team_hub(self.store.connect, self.canonical_path, 'inter-miami')
        self.assertIsNotNone(hub, '/inter-miami/ hub 404')
        self.assertEqual(hub['team']['name'], 'Inter Miami CF')
        self.assertEqual(hub['stats']['played'], 1)
        hub = build_team_hub(self.store.connect, self.canonical_path, 'inter')
        self.assertIsNotNone(hub)
        self.assertEqual(hub['team']['name'], 'Inter')

    def test_inter_milan_resolves_to_inter(self):
        # Cycle 184: 'inter-milan' is the club's standard English
        # name — it 404'd live on both surfaces although the data
        # is healthy ('inter' 200, squad 23, played 152). team_key
        # folds 'inter milan' to 'inter', so the subset rule sees
        # the single token {'inter'} and the guard refuses it
        # (two keys match live); the exact entry is keyed 'inter'
        # — the ref_key AFTER folding.
        hub = build_team_hub(self.store.connect, self.canonical_path, 'inter-milan')
        self.assertIsNotNone(hub, '/inter-milan/ hub 404')
        self.assertEqual(hub['team']['name'], 'Inter')
        self.assertEqual(hub['stats']['played'], 1)

    def test_inter_milan_without_inter_stays_unresolved(self):
        # The alias must not fabricate a club — and must not fall
        # through to a WRONG one: on the old code this resolved to
        # Inter Miami CF (the subset rule matched {'inter'} to its
        # key 'inter miami'). The exact branch is authoritative:
        # a missing target club resolves to None.
        from services.api.db import PrimaryStore
        p = Path('/tmp') / 'kooora-hubexact-miami2.db'
        cp = Path('/tmp') / 'kooora-hubexact-miami2-canonical.db'
        p.unlink(missing_ok=True); cp.unlink(missing_ok=True)
        store = PrimaryStore(p)
        with store.connect() as c:
            c.executescript(store.schema_sql())
            server.save_match(c, _match('espn-ex-miami2', 'Inter Miami CF', 'Chelsea',
                                        3, 1, '2026-11-23T20:00:00Z', league='MLS'), 'espn')
        self.assertIsNone(build_team_hub(store.connect, cp, 'inter-milan'))


class Ligue1SplitHubTests(unittest.TestCase):
    """Ligue 1 clubs split across provider spellings (audit cycle 159).

    Root cause (verified live 2026-12-04): football.json changed its
    Ligue 1 vocabulary between seasons — the 2022-23 archive files
    'RC Lens', 'Olympique Marseille', 'RC Strasbourg' and
    'RC Strasbourg Alsace' while the 2025-26 archive and ESPN use the
    short forms — and ESPN files Rennes as 'Stade Rennais' while the
    archive says 'Rennes'. team_key did not unite them, so each club
    fragmented into two (or three) hubs: the archive half showed an
    empty squad with no fixtures ('Rennes' 102 played / 0 squad) while
    the live half held the squad ('Stade Rennais' 39 / 20). The
    _NAME_ALIASES entries reunite all five clubs; the halves' date
    ranges are disjoint (archive ends 2026-05-17, live starts
    2026-11-28), so the union is a clean sum, not a double-count.
    """

    def setUp(self):
        from services.api.db import PrimaryStore
        from services.api.persistence import CanonicalStore
        self.primary_path = Path('/tmp') / 'kooora-hubligue1.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubligue1-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            fixtures = [
                # Rennes: archive spelling + ESPN spelling.
                ('espn-l1-1', 'Rennes', 'Lille', '2026-05-17T21:00:00Z'),
                ('espn-l1-2', 'Stade Rennais', 'Brest', '2026-11-29T16:15:00Z'),
                # Strasbourg: three spellings (live + two archive seasons).
                ('espn-l1-3', 'Strasbourg', 'Lyon', '2026-11-28T19:45:00Z'),
                ('espn-l1-4', 'RC Strasbourg', 'Nice', '2023-05-27T21:00:00Z'),
                ('espn-l1-5', 'RC Strasbourg Alsace', 'Toulouse', '2026-05-17T21:00:00Z'),
                # Auxerre: archive spelling + ESPN spelling.
                ('espn-l1-6', 'Auxerre', 'Nantes', '2026-05-17T21:00:00Z'),
                ('espn-l1-7', 'AJ Auxerre', 'Reims', '2026-11-29T19:00:00Z'),
                # Marseille: short form + 2022-23 long form.
                ('espn-l1-8', 'Marseille', 'Toulouse', '2026-05-17T21:00:00Z'),
                ('espn-l1-9', 'Olympique Marseille', 'Reims', '2023-05-27T21:00:00Z'),
                # Lens: short form + 2022-23 long form.
                ('espn-l1-10', 'Lens', 'Nice', '2026-05-17T21:00:00Z'),
                ('espn-l1-11', 'RC Lens', 'Lorient', '2023-05-27T21:00:00Z'),
            ]
            for mid, home, away, kickoff in fixtures:
                server.save_match(c, _match(mid, home, away, 2, 1, kickoff,
                                            league='Ligue 1'), 'espn')
        canonical = CanonicalStore(self.canonical_path)
        # Lineups filed under the live spellings only — the archive
        # halves must still see them after the fix.
        canonical.record_source('espn', 'lineup', 'espn-l1-2:stade-rennais',
                                {'team': 'Stade Rennais', 'fixture_id': 'espn-l1-2',
                                 'players': [{'name': 'A. Kalimuendo', 'starter': True, 'position': 'Forward', 'number': 9},
                                             {'name': 'B. Bourigeaud', 'starter': True, 'position': 'Midfielder', 'number': 14}]})
        canonical.record_source('espn', 'lineup', 'espn-l1-3:strasbourg',
                                {'team': 'Strasbourg', 'fixture_id': 'espn-l1-3',
                                 'players': [{'name': 'E. Emegha', 'starter': True, 'position': 'Forward', 'number': 9}]})

    def test_team_key_aliases_unite_ligue1_spellings(self):
        from services.api.providers.identity import team_key
        cases = [('Stade Rennais', 'rennes'), ('RC Strasbourg', 'strasbourg'),
                 ('RC Strasbourg Alsace', 'strasbourg'), ('AJ Auxerre', 'auxerre'),
                 ('Olympique Marseille', 'marseille'), ('RC Lens', 'lens')]
        for name, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(team_key(name), expected)

    def test_rennes_hub_unifies_archive_and_live(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'rennes')
        self.assertIsNotNone(hub)
        self.assertEqual(hub['stats']['played'], 2)
        self.assertIn('A. Kalimuendo', [p['name'] for p in hub['squad']])
        self.assertIn('B. Bourigeaud', [p['name'] for p in hub['squad']])
        hub2 = build_team_hub(self.store.connect, self.canonical_path, 'stade-rennais')
        self.assertIsNotNone(hub2)
        self.assertEqual(hub2['stats']['played'], 2)
        self.assertEqual(len(hub2['squad']), len(hub['squad']))

    def test_strasbourg_hub_unifies_three_spellings(self):
        for ref in ('strasbourg', 'rc-strasbourg', 'rc-strasbourg-alsace'):
            with self.subTest(ref=ref):
                hub = build_team_hub(self.store.connect, self.canonical_path, ref)
                self.assertIsNotNone(hub, f'/{ref}/ hub 404')
                self.assertEqual(hub['stats']['played'], 3)
                self.assertIn('E. Emegha', [p['name'] for p in hub['squad']])

    def test_auxerre_marseille_lens_hubs_unify(self):
        cases = [('auxerre', 'aj-auxerre', 2), ('marseille', 'olympique-marseille', 2),
                 ('lens', 'rc-lens', 2)]
        for short, long, played in cases:
            with self.subTest(club=short):
                hub = build_team_hub(self.store.connect, self.canonical_path, short)
                hub2 = build_team_hub(self.store.connect, self.canonical_path, long)
                self.assertIsNotNone(hub)
                self.assertIsNotNone(hub2)
                self.assertEqual(hub['stats']['played'], played)
                self.assertEqual(hub2['stats']['played'], played)


class StatsScopePluralTests(unittest.TestCase):
    """stats_scope must say '1 stored finished match' (singular).

    Root cause (verified live 2026-12-04, audit cycle 148): the hub
    always wrote 'matches', so low-history clubs (Benfica live:
    played 1) showed 'Computed from 1 stored finished matches
    only.' — a grammar slip on a real-data label rendered in
    <small> on the club page (apps/web/views/team.js).
    """

    def setUp(self):
        from services.api.db import PrimaryStore
        self.primary_path = Path('/tmp') / 'kooora-hubscope.db'
        self.canonical_path = Path('/tmp') / 'kooora-hubscope-canonical.db'
        self.primary_path.unlink(missing_ok=True)
        self.canonical_path.unlink(missing_ok=True)
        self.store = PrimaryStore(self.primary_path)
        with self.store.connect() as c:
            c.executescript(self.store.schema_sql())
            # Benfica plays 3 (2 home + 1 away), Porto 2, Sporting 1.
            server.save_match(c, _match('espn-sc-1', 'SL Benfica', 'FC Porto', 1, 0,
                                        '2026-11-22T19:45:00Z', league='Primeira Liga'), 'espn')
            server.save_match(c, _match('espn-sc-2', 'SL Benfica', 'Sporting CP', 2, 2,
                                        '2026-11-29T19:45:00Z', league='Primeira Liga'), 'espn')
            server.save_match(c, _match('espn-sc-3', 'FC Porto', 'SL Benfica', 0, 1,
                                        '2026-11-22T19:45:00Z', league='Primeira Liga'), 'espn')

    def test_one_match_is_singular(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'Sporting CP')
        self.assertIsNotNone(hub)
        self.assertEqual(hub['stats']['played'], 1)
        self.assertEqual(hub['stats_scope'],
                         'Computed from 1 stored finished match only.')

    def test_two_matches_stay_plural(self):
        hub = build_team_hub(self.store.connect, self.canonical_path, 'FC Porto')
        self.assertIsNotNone(hub)
        self.assertEqual(hub['stats']['played'], 2)
        self.assertEqual(hub['stats_scope'],
                         'Computed from 2 stored finished matches only.')


if __name__ == '__main__':
    unittest.main()
