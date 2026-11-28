"""Optional Redis cache adapter with a safe in-process fallback.

Redis is deliberately optional: core SQLite-backed app behavior remains available
when redis-py or a Redis server is absent.
"""
from __future__ import annotations
import json, os, threading, time

class Cache:
    def __init__(self, url=None, prefix='kooora:', default_ttl=30):
        self.url=url or os.getenv('REDIS_URL','')
        self.prefix=prefix
        self.default_ttl=max(1,int(default_ttl))
        self._local={}; self._lock=threading.RLock(); self._client=None
        self._last_connect_attempt=0.0
        self._ensure_client()

    def _ensure_client(self):
        if self._client is not None or not self.url:
            return self._client
        if time.monotonic()-self._last_connect_attempt < 5:
            return None
        self._last_connect_attempt=time.monotonic()
        try:
            import redis
            client=redis.Redis.from_url(self.url, decode_responses=True,
                socket_connect_timeout=1, socket_timeout=1)
            client.ping()
            self._client=client
        except Exception:
            self._client=None
        return self._client

    @property
    def backend(self):
        self._ensure_client()
        return 'redis' if self._client is not None else 'memory'

    def get(self,key,default=None):
        name=self.prefix+str(key)
        self._ensure_client()
        try:
            raw=self._client.get(name) if self._client else None
            if raw is not None: return json.loads(raw)
        except Exception:
            self._client=None
        with self._lock:
            entry=self._local.get(name)
            if not entry: return default
            expires,value=entry
            if expires and expires<=time.time():
                self._local.pop(name,None); return default
            return value

    def set(self,key,value,ttl=None):
        name=self.prefix+str(key); lifetime=self.default_ttl if ttl is None else max(1,int(ttl))
        self._ensure_client()
        try:
            if self._client:
                self._client.setex(name,lifetime,json.dumps(value,ensure_ascii=False))
                return True
        except Exception:
            self._client=None
        with self._lock: self._local[name]=(time.time()+lifetime,value)
        return False

    def delete(self,key):
        name=self.prefix+str(key)
        self._ensure_client()
        try:
            if self._client: self._client.delete(name)
        except Exception: self._client=None
        with self._lock: self._local.pop(name,None)


    def reset_limit(self, key):
        """Clear the failed-attempt window after a successful authentication."""
        name=self.prefix+'limit:'+str(key)
        self._ensure_client()
        try:
            if self._client:
                self._client.delete(name)
        except Exception:
            self._client=None
        with self._lock:
            self._local.pop(name,None)

    def allow(self, key, limit=20, window=300):
        """Distributed sliding-window limiter; process-local fallback if Redis is down."""
        limit=max(1,int(limit)); window=max(1,int(window)); name=self.prefix+'limit:'+str(key)
        self._ensure_client()
        now=time.time(); cutoff=now-window
        if self._client:
            try:
                script = """
                redis.call('ZREMRANGEBYSCORE', KEYS[1], 0, ARGV[1])
                local count = redis.call('ZCARD', KEYS[1])
                if count >= tonumber(ARGV[2]) then return 0 end
                redis.call('ZADD', KEYS[1], ARGV[4], ARGV[3])
                redis.call('EXPIRE', KEYS[1], ARGV[5])
                return 1
                """
                return bool(self._client.eval(script, 1, name, cutoff, limit,
                                              str(time.time_ns()), now, window+1))
            except Exception:
                self._client=None
        with self._lock:
            hits=[stamp for stamp in self._local.get(name,(None,[]))[1] if stamp>cutoff]
            if len(hits)>=limit:
                self._local[name]=(now+window,hits); return False
            hits.append(now); self._local[name]=(now+window,hits)
            return True
