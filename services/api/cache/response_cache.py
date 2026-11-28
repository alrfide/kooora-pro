"""Version-aware response cache with Redis or process-local storage.

Only anonymous, public GET responses are cached. A single generation key lets
one write invalidate every cached response across instances sharing Redis;
without Redis the fallback stays correct for the serving process.
"""
from __future__ import annotations

import threading
import time
import urllib.parse

from services.api.cache.redis_cache import Cache

GENERATION_KEY = "generation"
_GENERATION_TTL = 365 * 24 * 3600


class ResponseCache:
    def __init__(self, backend: Cache | None = None, ttl: int | None = None):
        self._cache = backend or Cache(prefix="kooora:http:", default_ttl=ttl or 20)
        self._lock = threading.Lock()

    @staticmethod
    def key(method: str, path: str, query: str = "") -> str:
        normalized = urllib.parse.urlencode(
            sorted(urllib.parse.parse_qsl(query, keep_blank_values=True)))
        return f"{method.upper()}:{path}" + (f"?{normalized}" if normalized else "")

    def _generation(self) -> int:
        value = self._cache.get(GENERATION_KEY, 0)
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    def get(self, key: str) -> dict | None:
        entry = self._cache.get(key)
        if not isinstance(entry, dict):
            return None
        if entry.get("generation") != self._generation():
            return None
        return entry

    def set(self, key: str, payload, status: int = 200) -> None:
        self._cache.set(key, {"generation": self._generation(),
                              "payload": payload, "status": status})

    def invalidate_all(self) -> int:
        """Bump the generation; every previous entry becomes a miss."""
        with self._lock:
            current = self._generation()
            next_generation = max(current + 1, time.time_ns())
            self._cache.set(GENERATION_KEY, next_generation, _GENERATION_TTL)
            return next_generation

    @property
    def backend(self) -> str:
        return self._cache.backend
