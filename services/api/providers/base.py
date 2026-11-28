"""Provider registry and contract for the multi-provider data layer.

Iteration 53 mandate: NO single data source. Every provider owns a
DOMAIN of responsibility (the sections/fields it is authoritative for),
registers its capabilities here, and feeds the same canonical record
shape the ESPN provider already produces::

    {'id', 'home', 'away', 'home_score', 'away_score', 'status',
     'minute', 'kickoff', 'league', 'country', 'source', 'demo',
     'events': [...]}

A provider module exposes ``SOURCE``, ``parse_*`` pure functions and
``fetch_*`` network functions (stdlib urllib only, bounded timeout,
response-size cap — the discipline established by espn.py). Sync
scripts under services/workers/ call the fetchers and hand records to
``services.api.sync.multi_provider.upsert_records`` which de-duplicates
them into the primary store via ``services.api.providers.identity``.

Domains of responsibility (full detail in docs/PROVIDERS.md):

* espn          — live scores, fixtures/results and standings across
                  all 22 verified leagues; match-centre enrichment
                  (events, lineups, statistics, venues); league news.
* openligadb    — German football authority: Bundesliga / 2. Bundesliga
                  fixtures, results (incl. goal scorers) and tables,
                  used as the independent cross-check + owner for
                  German data when ESPN and OpenLigaDB disagree on
                  descriptive fields (never on live score priority).
* thesportsdb   — club & player metadata: badges, stadiums/venues,
                  formed year, alternate names (aliases feed the dedup
                  layer), squad lists and player bios. It NEVER owns
                  scores or fixture status.
* football-json — OpenFootball archive (CC0): historical results and
                  past-season fixtures. Never live; lowest merge
                  priority for scores so it cannot overwrite a live
                  provider's view of a current fixture (Phase 2).
* football-data — football-data.org v4 cross-check for fixtures /
                  results / standings, DISABLED until the owner
                  registers a free token (FOOTBALL_DATA_TOKEN).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    domains: tuple[str, ...]
    capabilities: frozenset[str]
    requires_key: bool
    notes: str = ''


REGISTRY: dict[str, ProviderSpec] = {
    'espn': ProviderSpec(
        name='espn',
        domains=('fixtures', 'results', 'live_scores', 'standings',
                 'match_events', 'lineups', 'statistics', 'news'),
        capabilities=frozenset({'fixtures', 'standings', 'summary', 'news'}),
        requires_key=False,
        notes='Unofficial public ESPN site API; 22 verified league slugs.'),
    'openligadb': ProviderSpec(
        name='openligadb',
        domains=('fixtures', 'results', 'standings'),
        capabilities=frozenset({'fixtures', 'standings'}),
        requires_key=False,
        notes='Community-run German football API, no key. Owns German '
              'league cross-check data (bl1/bl2).'),
    'thesportsdb': ProviderSpec(
        name='thesportsdb',
        domains=('team_metadata', 'player_bios', 'squads'),
        capabilities=frozenset({'teams', 'players'}),
        requires_key=False,
        notes='Free tier with the documented public test key (env '
              'THESPORTSDB_KEY overrides). Owns badges, venues, '
              'aliases and bios — never scores.'),
    'api-football': ProviderSpec(
        name='api-football',
        domains=('fixtures', 'results', 'live_scores'),
        capabilities=frozenset({'fixtures'}),
        requires_key=True,
        notes='Licensed production path; active only when APIFOOTBALL_KEY is set.'),
    'football-json': ProviderSpec(
        name='football-json',
        domains=('historical_results', 'fixtures', 'results'),
        capabilities=frozenset({'fixtures'}),
        requires_key=False,
        notes='OpenFootball football.json archive (CC0-1.0, verified). '
              'Historical backbone: complete past seasons, no key, no '
              'rate limit. NOT a live or same-day source.'),
    'football-data': ProviderSpec(
        name='football-data',
        domains=('fixtures', 'results', 'standings'),
        capabilities=frozenset({'fixtures', 'standings', 'teams'}),
        requires_key=True,
        notes='football-data.org v4 (ADOPT-CONDITIONAL, Phase 1 audit): '
              'adapter built but DISABLED until the owner registers a '
              'free token in FOOTBALL_DATA_TOKEN. No calls are made '
              'while the token is unset.'),
}

# Per-field merge priority: earlier provider wins for that field.
# Providers not listed rank below all listed ones (see provider_rank).
FIELD_PRIORITY: dict[str, tuple[str, ...]] = {
    'home_score': ('espn', 'api-football', 'football-data', 'openligadb', 'football-json'),
    'away_score': ('espn', 'api-football', 'football-data', 'openligadb', 'football-json'),
    'status': ('espn', 'api-football', 'football-data', 'openligadb', 'football-json'),
    'minute': ('espn', 'api-football'),
    'kickoff': ('espn', 'api-football', 'football-data', 'openligadb', 'football-json'),
    'league': ('espn', 'openligadb', 'football-data', 'football-json'),
    'country': ('espn', 'openligadb', 'thesportsdb', 'football-data', 'football-json'),
    'venue': ('thesportsdb', 'espn', 'openligadb', 'football-data'),
    'home_logo': ('thesportsdb', 'espn'),
    'away_logo': ('thesportsdb', 'espn'),
    'badge': ('thesportsdb',),
    'formed_year': ('thesportsdb',),
}


def provider_rank(field_name: str, source: str | None) -> int:
    """Lower is stronger. Unlisted providers rank below listed ones."""
    order = FIELD_PRIORITY.get(field_name, ())
    if source in order:
        return order.index(source)
    return len(order) + 1


def providers_for(domain: str) -> list[str]:
    return [name for name, spec in REGISTRY.items() if domain in spec.domains]
