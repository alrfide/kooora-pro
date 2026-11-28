"""Per-domain cache policy for the FreeSportsDataEngine (Phase 2).

Replaces the flat 20-30 s TTL the gateway used for everything (audit
§A.8): finished results were expiring like live scores, and news was
re-fetched in a 22-league fan-out every 30 s. Each domain now carries
its own freshness window, driven by how fast the underlying facts can
actually change:

====================== ========= ============================================
domain                 TTL       rationale
====================== ========= ============================================
live_scores            30 s      scores move minute-to-minute while matches run
fixtures_today         120 s     today's list changes only on postponement/news
fixtures               1 h       future fixtures are announced days ahead
results                None      final results are immutable — archive tier,
                                never expires (corrections arrive as merges)
standings              15 min    tables move only when results land; the engine
                                also invalidates standings when a refresh
                                stores new final results
news                   30 min    headlines are not a per-second product; this
                                TTL is what kills the /api/news fan-out cost
match_summary          120 s     live match-centre enrichment
match_summary_final    24 h      a finished match's summary never changes
team_metadata          24 h      badges/venues/formed year (TheSportsDB domain)
player_bios            24 h      bios/squads change on transfer news, refreshed
                                by the weekly metadata sync
squads                 24 h      see player_bios
historical_results     None      immutable CC0 archive tier
evaluation             6 h       walk-forward metrics over stored history;
                                 keyed by a history fingerprint and
                                 invalidated when new results land
====================== ========= ============================================

A TTL of None means "no expiry": the entry stays fresh forever and is
only replaced by an explicit re-put or invalidation.

``DomainCache`` wraps any backing cache exposing ``get(key)`` /
``set(key, value, ttl)`` / ``delete(key)`` (the gateway passes its
APP_CACHE, which is Redis-backed when configured and in-process
otherwise); with no backing cache it keeps an in-process dict. Entries
are envelopes ``{'items', 'source', 'fetched_at'}`` (or ``{'payload',
...}`` for single-object domains) so freshness is computed from the
stored timestamp and provenance travels with the data, independent of
the backing store's own eviction. The backing entry is retained well
past the freshness window (``RETENTION_FACTOR``) so stale data remains
available as an honest fallback when a provider is down — stale is
always labelled stale, never served as live.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable

# domain -> freshness TTL in seconds (None = never expires)
CACHE_POLICY: dict[str, float | None] = {
    'live_scores': 30.0,
    'fixtures_today': 120.0,
    'fixtures': 3600.0,
    'results': None,
    'standings': 900.0,
    'news': 1800.0,
    'match_summary': 120.0,
    'match_summary_final': 86400.0,
    'team_metadata': 86400.0,
    'player_bios': 86400.0,
    'squads': 86400.0,
    'historical_results': None,
    'evaluation': 21600.0,  # walk-forward metrics over stored history;
                            # the gateway keys entries by a history
                            # fingerprint (row count + last fixture id),
                            # so new results mint a fresh entry instead of
                            # serving stale metrics; note_results_changed
                            # invalidates the domain too
}

# How long the backing store keeps an entry after it goes stale, so a
# provider outage can still be answered with labelled stale data.
RETENTION_FACTOR = 8
MIN_RETENTION_SECONDS = 3600.0
MAX_RETENTION_SECONDS = 7 * 86400.0


def ttl_for(domain: str) -> float | None:
    """Freshness TTL for a domain; unknown domains default to 120 s."""
    return CACHE_POLICY.get(domain, 120.0)


def retention_for(domain: str) -> float:
    """Backing-store lifetime for a domain entry (freshness + stale window)."""
    ttl = ttl_for(domain)
    if ttl is None:
        return MAX_RETENTION_SECONDS
    return min(MAX_RETENTION_SECONDS, max(MIN_RETENTION_SECONDS, ttl * RETENTION_FACTOR))


def is_fresh(domain: str, fetched_at: float | None, now: float | None = None) -> bool:
    if fetched_at is None:
        return False
    ttl = ttl_for(domain)
    if ttl is None:
        return True
    return (now if now is not None else time.time()) - fetched_at < ttl


class DomainCache:
    """Envelope cache with per-domain freshness over any backing cache.

    ``key_for`` maps (domain, key) to the backing key; the gateway uses
    it to keep the historical APP_CACHE keys for standings/news/summary
    so existing cache invalidation (and tests) keep working.
    """

    def __init__(self, backing: Any = None,
                 key_for: Callable[[str, str], str] | None = None,
                 clock: Callable[[], float] = time.time):
        self._backing = backing
        self._key_for = key_for or (lambda domain, key: f'engine:{domain}:{key}')
        self._clock = clock
        self._local: dict[str, dict] = {}
        self._known: dict[str, set[str]] = {}
        self._lock = threading.RLock()

    def _backing_key(self, domain: str, key: str) -> str:
        return self._key_for(domain, key)

    def get_entry(self, domain: str, key: str) -> dict | None:
        """Return the stored envelope (fresh or stale) or None."""
        backing_key = self._backing_key(domain, key)
        if self._backing is not None:
            value = self._backing.get(backing_key)
            return value if isinstance(value, dict) else None
        with self._lock:
            entry = self._local.get(backing_key)
            return dict(entry) if entry is not None else None

    def get_fresh(self, domain: str, key: str) -> dict | None:
        """Return the envelope only when it is inside its freshness TTL."""
        entry = self.get_entry(domain, key)
        if entry is None:
            return None
        fetched_at = entry.get('fetched_at')
        if fetched_at is None:
            # Legacy entries written before envelopes existed (the old
            # gateway stored {'items': [...]} with no timestamp) are
            # treated as fresh: they were written moments ago by the
            # code path this engine replaces.
            return entry
        return entry if is_fresh(domain, fetched_at, self._clock()) else None

    def put(self, domain: str, key: str, items: Any = None, *,
            source: str | None = None, payload: Any = None) -> dict:
        entry: dict[str, Any] = {'source': source, 'fetched_at': self._clock()}
        if payload is not None:
            entry['payload'] = payload
        else:
            entry['items'] = items
        backing_key = self._backing_key(domain, key)
        with self._lock:
            self._known.setdefault(domain, set()).add(backing_key)
        if self._backing is not None:
            self._backing.set(backing_key, entry, int(retention_for(domain)))
        else:
            with self._lock:
                self._local[backing_key] = entry
        return entry

    def invalidate(self, domain: str, key: str | None = None) -> None:
        """Drop one entry, or every entry of a domain when key is None.

        Domain-wide invalidation deletes every key this process has
        written for the domain (tracked at put time) from both the
        backing cache and the in-process store — exactly the entries
        this process serves, which is the scope that matters for the
        gateway's standings invalidation when new results land.
        """
        if key is not None:
            backing_key = self._backing_key(domain, key)
            if self._backing is not None:
                self._backing.delete(backing_key)
            with self._lock:
                self._local.pop(backing_key, None)
                self._known.get(domain, set()).discard(backing_key)
            return
        with self._lock:
            keys = list(self._known.get(domain, set()))
            self._known[domain] = set()
            prefix = self._key_for(domain, '')
            keys += [k for k in self._local if k.startswith(prefix)]
        for backing_key in keys:
            if self._backing is not None:
                self._backing.delete(backing_key)
            with self._lock:
                self._local.pop(backing_key, None)


def envelope(domain: str, items: Any, source: str | None,
             fetched_at: float | None, *, stale: bool = False) -> dict:
    """Provenance envelope surfaced in API responses for a domain read."""
    return {'domain': domain, 'items': items, 'source': source,
            'updated_at': int(fetched_at) if fetched_at else None,
            'stale': stale}
