"""FreeSportsDataEngine — the unified data facade (Phase 2, audit §D.1).

One entry point between the HTTP handlers and the provider layer.
Handlers ask the ENGINE for domain data (standings, news, match
summaries, stored fixtures/results/live scores/history); the engine
resolves providers through ``services.api.providers.base.REGISTRY``,
applies the per-domain cache policy (``cache_policy``), wraps every
provider fetch in retry-with-backoff (``retry``) and records provider
health (``health``). Providers are never called from a handler
directly any more for the migrated surfaces:

* ``GET /api/news`` — was a serial 22-league live fan-out on a 30 s
  cache (measured 9.57 s in the Phase 1 audit). Now: per-league
  30-minute freshness, concurrent cold fetches, stale-while-revalidate
  background refresh, per-league failure isolation, and provenance
  (``source`` + ``updated_at`` + ``stale``) in the response.
* ``GET /api/stats/standings`` and the SEO league pages — were a live
  ESPN fetch on a 30 s cache. Now: 15-minute freshness with labelled
  stale fallback; the gateway invalidates standings whenever a
  provider refresh stores new final results.
* Match-centre summary enrichment — was a live fetch on a 30 s cache.
  Now: 120 s for live matches, 24 h for finished ones (immutable).

Stored-catalogue reads (fixtures/results/live/history) are served
from the primary store through the same facade so future handlers
have exactly one place to ask. The store remains the archive tier:
final results never expire from it.

Everything is dependency-injected (fetchers, cache, clock, sleep,
background spawner) so the engine is unit-testable with fakes and no
network. Fetchers are callables resolved by the gateway at call time,
which keeps provider modules monkey-patchable in tests.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from services.api.engine import cache_policy
from services.api.engine.cache_policy import DomainCache, envelope, ttl_for
from services.api.engine.health import ProviderHealth
from services.api.engine.retry import call_with_retry
from services.api.providers import base as provider_base
from services.api.providers.identity import league_key

LIVE_STATUSES = {'1H', 'HT', '2H', 'ET', 'P', 'LIVE'}
FINAL_STATUSES = {'FT', 'AET', 'PEN'}
FIXTURE_STATUSES = {'NS', 'TBD'}


def _background_thread(fn: Callable[[], Any]) -> None:
    threading.Thread(target=fn, daemon=True, name='kooora-engine-refresh').start()


class FreeSportsDataEngine:
    """Unified domain facade over the provider registry + the store."""

    def __init__(self, *, cache: DomainCache | None = None,
                 health: ProviderHealth | None = None,
                 standings_fetcher: Callable[[str], list[dict]] | None = None,
                 news_fetcher: Callable[[str, int], list[dict]] | None = None,
                 summary_fetcher: Callable[[str, str], dict] | None = None,
                 teams_fetcher: Callable[[], list] | None = None,
                 leagues_fetcher: Callable[[], list] | None = None,
                 store_matches: Callable[[], list[dict]] | None = None,
                 spawn: Callable[[Callable[[], Any]], Any] | None = None,
                 clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], Any] = time.sleep,
                 retries: int = 2):
        self.cache = cache or DomainCache(clock=clock)
        self.health = health or ProviderHealth()
        self._standings_fetcher = standings_fetcher
        self._news_fetcher = news_fetcher
        self._summary_fetcher = summary_fetcher
        self._teams_fetcher = teams_fetcher
        self._leagues_fetcher = leagues_fetcher
        self._store_matches = store_matches
        self._spawn = spawn or _background_thread
        self._clock = clock
        self._sleep = sleep
        self._retries = retries
        self._refreshing: set[tuple[str, str]] = set()
        self._refresh_lock = threading.Lock()

    # -- registry ----------------------------------------------------
    def providers_for_domain(self, domain: str) -> list[str]:
        return provider_base.providers_for(domain)

    def health_snapshot(self) -> dict:
        snap = self.health.snapshot()
        return {'engine': 'FreeSportsDataEngine',
                'providers': snap['providers'],
                'domains': {domain: provider_base.providers_for(domain)
                            for domain in cache_policy.CACHE_POLICY}}

    # -- internal helpers ---------------------------------------------
    def _fetch(self, provider: str, fn: Callable[[], Any]) -> Any:
        return call_with_retry(fn, provider=provider, health=self.health,
                               retries=self._retries, sleep=self._sleep)

    def _spawn_once(self, domain: str, key: str, work: Callable[[], Any]) -> bool:
        token = (domain, key)
        with self._refresh_lock:
            if token in self._refreshing:
                return False
            self._refreshing.add(token)

        def runner():
            try:
                work()
            except Exception:
                pass  # background refresh failures surface via health
            finally:
                with self._refresh_lock:
                    self._refreshing.discard(token)
        self._spawn(runner)
        return True

    def _entry_result(self, domain: str, entry: dict) -> dict:
        fetched_at = entry.get('fetched_at')
        # Entries without a timestamp are legacy writes from the code
        # path this engine replaces; they were stored moments ago and
        # count as fresh (see cache_policy.DomainCache.get_fresh).
        fresh = fetched_at is None or \
            cache_policy.is_fresh(domain, fetched_at, self._clock())
        return {'items': entry.get('items'),
                'source': entry.get('source'),
                'updated_at': int(entry['fetched_at']) if entry.get('fetched_at') else None,
                'stale': not fresh}

    # -- standings ------------------------------------------------------
    def standings(self, slug: str, provider: str = 'espn') -> dict:
        """Standings rows for a league slug, policy-cached.

        Returns an envelope {'items', 'source', 'updated_at', 'stale'}.
        Fresh cache is served directly; a stale entry is served
        labelled stale while a single background refresh runs; with no
        entry the fetch is synchronous and its failure propagates (the
        gateway then falls back to its locally computed table).
        """
        domain = 'standings'
        entry = self.cache.get_entry(domain, slug)
        if entry is not None and entry.get('items') is not None:
            result = self._entry_result(domain, entry)
            if result['stale']:
                self._spawn_once(domain, slug, lambda: self._refresh_standings(slug, provider))
            return result
        rows = self._fetch(provider, lambda: self._require(self._standings_fetcher, 'standings')(slug))
        entry = self.cache.put(domain, slug, rows, source=provider)
        return self._entry_result(domain, entry)

    def _refresh_standings(self, slug: str, provider: str) -> None:
        rows = self._fetch(provider, lambda: self._require(self._standings_fetcher, 'standings')(slug))
        self.cache.put('standings', slug, rows, source=provider)

    def note_results_changed(self) -> None:
        """Invalidate standings: new final results may have moved tables.

        Cached walk-forward evaluations are dropped for the same reason
        (they are additionally keyed by a history fingerprint, so this
        is belt-and-braces against serving metrics computed without the
        newest results)."""
        self.cache.invalidate('standings')
        self.cache.invalidate('evaluation')
        self.cache.invalidate('team_metadata')

    # -- catalogue indexes (teams / leagues) ------------------------------
    def _catalogue_index(self, key: str, fetcher: Callable[[], list] | None,
                         domain: str = 'team_metadata') -> dict:
        """Derived catalogue index (team names / league list) under the
        team_metadata policy (24 h freshness).

        Phase 6: the /api/teams and /api/leagues handlers used to call
        the gateway's matches() and re-derive these lists from every
        stored match payload on every request — a full catalogue parse
        (~7.4k JSON payloads) to produce a few hundred names, measured
        at 2.06-2.30 s warm on the free tier in the Phase 1 audit. The
        fetchers now read indexed SQL columns, and the result is
        envelope-cached: fresh entries are served directly, stale ones
        are served labelled stale while one background rebuild runs.
        Returns {'items', 'source', 'updated_at', 'stale'}.
        """
        entry = self.cache.get_entry(domain, key)
        if entry is not None and entry.get('items') is not None:
            result = self._entry_result(domain, entry)
            if result['stale']:
                self._spawn_once(domain, key,
                                 lambda: self._refresh_index(domain, key, fetcher))
            return result
        items = self._fetch('store', lambda: self._require(fetcher, key)())
        entry = self.cache.put(domain, key, items, source='store')
        return self._entry_result(domain, entry)

    def _refresh_index(self, domain: str, key: str,
                       fetcher: Callable[[], list] | None) -> None:
        items = self._fetch('store', lambda: self._require(fetcher, key)())
        self.cache.put(domain, key, items, source='store')

    def teams(self) -> dict:
        """Sorted distinct team names appearing in stored matches."""
        return self._catalogue_index('teams', self._teams_fetcher)

    def leagues(self) -> dict:
        """Distinct {name, country} league rows from stored matches."""
        return self._catalogue_index('leagues', self._leagues_fetcher)

    # -- news ------------------------------------------------------------
    def news_for_leagues(self, slugs: list[str], limit: int = 50,
                         provider: str = 'espn') -> dict:
        """Headlines per league with per-league caching and isolation.

        Returns {'leagues': {slug: {'items', 'updated_at', 'stale'}},
        'failures': int, 'updated_at': int|None, 'stale': bool}.
        A league whose fetch fails counts as a failure ONLY when it
        has no cached rows at all; a stale cache is served (labelled)
        and refreshed in the background instead of failing the whole
        request — the old handler fanned out serially and one slow
        league taxed all 22.
        """
        domain = 'news'
        leagues: dict[str, dict] = {}
        cold: list[str] = []
        stale_slugs: list[str] = []
        for slug in slugs:
            entry = self.cache.get_entry(domain, slug)
            if entry is not None and entry.get('items') is not None:
                result = self._entry_result(domain, entry)
                leagues[slug] = result
                if result['stale']:
                    stale_slugs.append(slug)
            else:
                cold.append(slug)
        failures = 0
        if cold:
            fetcher = self._require(self._news_fetcher, 'news')

            def fetch_one(slug: str):
                try:
                    return slug, self._fetch(provider, lambda: fetcher(slug, limit)), None
                except Exception as exc:  # per-league isolation
                    return slug, None, exc

            with ThreadPoolExecutor(max_workers=min(8, len(cold))) as pool:
                for slug, rows, error in pool.map(fetch_one, cold):
                    if error is not None:
                        failures += 1
                        continue
                    entry = self.cache.put(domain, slug, rows, source=provider)
                    leagues[slug] = self._entry_result(domain, entry)
        for slug in stale_slugs:
            self._spawn_once(domain, slug,
                             lambda s=slug: self._refresh_news(s, limit, provider))
        updated = [r['updated_at'] for r in leagues.values() if r.get('updated_at')]
        return {'leagues': leagues, 'failures': failures,
                'updated_at': max(updated) if updated else None,
                'stale': any(r['stale'] for r in leagues.values())}

    def _refresh_news(self, slug: str, limit: int, provider: str) -> None:
        rows = self._fetch(provider, lambda: self._require(self._news_fetcher, 'news')(slug, limit))
        self.cache.put('news', slug, rows, source=provider)

    # -- match summary ---------------------------------------------------
    def summary(self, slug: str, event_id: str, *, finished: bool = False,
                provider: str = 'espn') -> dict:
        """Parsed match summary, cached per the summary policy domains.

        Finished matches are immutable: 24 h freshness. Live matches:
        120 s. A stale entry is served while a background refresh
        runs; with no entry the fetch is synchronous and failures
        propagate (the gateway then serves the stored centre only).
        Legacy cache values (the raw parsed dict the old gateway
        stored) are honoured as fresh payloads.
        """
        domain = 'match_summary_final' if finished else 'match_summary'
        key = f'{slug}:{event_id}'
        entry = self.cache.get_entry(domain, key)
        if entry is not None:
            payload = entry.get('payload')
            if payload is None and 'fetched_at' not in entry and 'items' not in entry:
                return entry  # legacy raw parsed dict
            if payload is not None:
                fresh = entry.get('fetched_at') is None or \
                    cache_policy.is_fresh(domain, entry['fetched_at'], self._clock())
                if not fresh:
                    self._spawn_once(domain, key,
                                     lambda: self._refresh_summary(slug, event_id, domain, provider))
                return payload
        parsed = self._fetch(provider, lambda: self._require(self._summary_fetcher, 'summary')(slug, event_id))
        self.cache.put(domain, key, source=provider, payload=parsed)
        return parsed

    def _refresh_summary(self, slug: str, event_id: str, domain: str, provider: str) -> None:
        parsed = self._fetch(provider, lambda: self._require(self._summary_fetcher, 'summary')(slug, event_id))
        self.cache.put(domain, f'{slug}:{event_id}', source=provider, payload=parsed)

    # -- stored catalogue domains ----------------------------------------
    def _stored(self, domain: str, predicate: Callable[[dict], bool]) -> dict:
        if self._store_matches is None:
            raise RuntimeError('FreeSportsDataEngine: no store_matches reader configured')
        items = [m for m in self._store_matches() if predicate(m)]
        sources = sorted({src for m in items
                          for src in (list((m.get('sources') or {}).keys())
                                      if isinstance(m.get('sources'), dict)
                                      else [m.get('source')]) if src})
        stamps = [m['updated_at'] for m in items if isinstance(m.get('updated_at'), (int, float))]
        result = envelope(domain, items, sources[0] if len(sources) == 1 else None,
                          max(stamps) if stamps else None)
        result['sources'] = sources
        result['count'] = len(items)
        return result

    def fixtures(self, window: tuple[str, str] | None = None) -> dict:
        """Upcoming fixtures from the store (status NS/TBD), optional
        ISO window (start, end) applied to the kickoff string."""
        def keep(m: dict) -> bool:
            if m.get('status') not in FIXTURE_STATUSES:
                return False
            return _in_window(m, window)
        return self._stored('fixtures', keep)

    def results(self, window: tuple[str, str] | None = None) -> dict:
        """Final results from the store archive tier (FT/AET/PEN)."""
        def keep(m: dict) -> bool:
            return m.get('status') in FINAL_STATUSES and _in_window(m, window)
        return self._stored('results', keep)

    def live_scores(self) -> dict:
        """Matches currently in play, from the store."""
        return self._stored('live_scores', lambda m: m.get('status') in LIVE_STATUSES)

    def historical(self, season: str, league: str | None = None) -> dict:
        """Stored matches for one season (e.g. '2024-25', or a calendar
        year '2025'), optionally restricted to one competition. This is
        the read path over the football.json historical backbone."""
        start, end = season_window(season)

        def keep(m: dict) -> bool:
            kickoff = str(m.get('kickoff') or '')
            if not (start <= kickoff <= end):
                return False
            return league is None or league_key(m.get('league')) == league_key(league)
        return self._stored('historical_results', keep)

    # -- misc --------------------------------------------------------------
    @staticmethod
    def _require(fetcher: Any, domain: str) -> Any:
        if fetcher is None:
            raise RuntimeError(f'FreeSportsDataEngine: no fetcher configured for {domain}')
        return fetcher


def _in_window(match: dict, window: tuple[str, str] | None) -> bool:
    if window is None:
        return True
    kickoff = str(match.get('kickoff') or '')
    return window[0] <= kickoff <= window[1]


def season_window(season: str) -> tuple[str, str]:
    """ISO (start, end) for a season label: '2024-25' is the European
    Aug->Jul season; a bare '2025' is a calendar-year season."""
    text = str(season).strip()
    if '-' in text:
        start_year = int(text.split('-', 1)[0])
        return f'{start_year}-08-01T00:00:00Z', f'{start_year + 1}-07-31T23:59:59Z'
    year = int(text)
    return f'{year}-01-01T00:00:00Z', f'{year}-12-31T23:59:59Z'


__all__ = ['FreeSportsDataEngine', 'DomainCache', 'ProviderHealth',
           'cache_policy', 'ttl_for', 'envelope', 'season_window',
           'LIVE_STATUSES', 'FINAL_STATUSES', 'FIXTURE_STATUSES']
