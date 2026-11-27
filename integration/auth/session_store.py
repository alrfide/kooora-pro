"""Redis-backed expiring session map with process-local fallback.

The mapping interface intentionally matches the subset used by server.py.
Redis is optional; without it sessions remain process-local and horizontal
session sharing is unavailable.
"""
from __future__ import annotations
import json, os, threading, time
from collections.abc import MutableMapping

_MISSING = object()

class SessionStore(MutableMapping):
    def __init__(self, namespace: str, redis_url: str | None = None, default_ttl: int = 28800,
                 require_redis: bool = False):
        self.namespace = namespace.rstrip(":") + ":"
        self.default_ttl = max(60, int(default_ttl))
        self.require_redis = bool(require_redis)
        self._local = {}
        self._lock = threading.RLock()
        self._client = None
        self._url = redis_url if redis_url is not None else os.getenv("REDIS_URL", "")
        self._last_connect_attempt = 0.0
        self._ensure_client()

    def _ensure_client(self):
        if self._client is not None or not self._url:
            return self._client
        if time.monotonic() - self._last_connect_attempt < 5:
            return None
        self._last_connect_attempt = time.monotonic()
        try:
            import redis
            client = redis.Redis.from_url(self._url, decode_responses=True,
                socket_connect_timeout=1, socket_timeout=1)
            client.ping()
            self._client = client
        except Exception:
            self._client = None
        return self._client

    @property
    def backend(self):
        self._ensure_client()
        if self._client is not None:
            return "redis"
        return "unavailable" if self.require_redis else "memory"

    def _require_backend(self):
        self._ensure_client()
        if self.require_redis and self._client is None:
            raise RuntimeError("Redis is required for shared sessions but is unavailable")

    def _key(self, key):
        return self.namespace + str(key)

    def __getitem__(self, key):
        name = self._key(key)
        self._require_backend()
        if self._client:
            try:
                raw = self._client.get(name)
                if raw is not None:
                    value = json.loads(raw)
                    if isinstance(value, dict) and value.get("_kooora_exp", 0) <= time.time():
                        self._client.delete(name)
                        raise KeyError(key)
                    return value.get("value") if isinstance(value, dict) and "_kooora_exp" in value else value
            except KeyError:
                raise
            except Exception:
                self._client = None
                self._require_backend()
        with self._lock:
            entry = self._local.get(name)
            if entry is None:
                raise KeyError(key)
            expires, value = entry
            if expires and expires <= time.time():
                self._local.pop(name, None)
                raise KeyError(key)
            return value

    def __setitem__(self, key, value):
        name = self._key(key)
        self._require_backend()
        expires_at = value.get("expires_at") if isinstance(value, dict) else None
        if expires_at and float(expires_at) <= time.time():
            self.__delitem__(key) if key in self else None
            return
        ttl = max(1, int(expires_at - time.time())) if expires_at else self.default_ttl
        payload = json.dumps({"_kooora_exp": time.time() + ttl, "value": value}, ensure_ascii=False)
        self._ensure_client()
        if self._client:
            try:
                self._client.setex(name, ttl, payload)
                return
            except Exception:
                self._client = None
                self._require_backend()
        with self._lock:
            self._local[name] = (time.time() + ttl, value)

    def __delitem__(self, key):
        name = self._key(key)
        self._require_backend()
        existed = False
        if self._client:
            try:
                existed = bool(self._client.delete(name))
            except Exception:
                self._client = None
                self._require_backend()
        with self._lock:
            existed = self._local.pop(name, None) is not None or existed
        if not existed:
            raise KeyError(key)

    def __iter__(self):
        keys = set()
        self._require_backend()
        if self._client:
            try:
                keys.update(k[len(self.namespace):] for k in self._client.scan_iter(match=self.namespace + "*"))
            except Exception:
                self._client = None
                self._require_backend()
        with self._lock:
            keys.update(k[len(self.namespace):] for k in self._local)
        for key in keys:
            try:
                self[key]
                yield key
            except KeyError:
                continue

    def __len__(self):
        return sum(1 for _ in self)

    def clear(self):
        for key in list(self):
            try:
                del self[key]
            except KeyError:
                pass

    def pop(self, key, default=_MISSING):
        try:
            value = self[key]
        except KeyError:
            if default is not _MISSING:
                return default
            raise
        try:
            del self[key]
        except KeyError:
            pass
        return value

    def items(self):
        for key in list(self):
            try:
                yield key, self[key]
            except KeyError:
                continue
