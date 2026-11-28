"""Redis Pub/Sub invalidation bus for cross-process live-update wakeups.

The bus carries invalidation events, not authoritative match data. Consumers must
reload from the configured shared database. Local-only operation remains
supported for single-instance deployments.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from contextlib import contextmanager


class EventBus:
    def __init__(self, url: str | None = None, channel: str | None = None,
                 require_redis: bool = False):
        self.url = (url if url is not None else os.getenv("REDIS_URL", "")).strip()
        self.channel = channel or os.getenv("REDIS_EVENTS_CHANNEL", "kooora:stream:events")
        self.require_redis = bool(require_redis)
        self.instance_id = uuid.uuid4().hex
        self._client = None
        self._last_attempt = 0.0

    def _connect(self):
        if self._client is not None:
            return self._client
        if not self.url or time.monotonic() - self._last_attempt < 5:
            return None
        self._last_attempt = time.monotonic()
        try:
            import redis
            client = redis.Redis.from_url(
                self.url, decode_responses=True,
                socket_connect_timeout=1, socket_timeout=2,
                health_check_interval=30,
            )
            client.ping()
            self._client = client
        except Exception:
            self._client = None
        return self._client

    @property
    def backend(self) -> str:
        return "redis" if self._connect() is not None else (
            "unavailable" if self.require_redis else "local"
        )

    def publish(self, reason: str, revision: int | None = None) -> bool:
        """Publish a small invalidation envelope. Returns True only on Redis."""
        client = self._connect()
        if client is None:
            if self.require_redis:
                raise RuntimeError("Redis is required for distributed stream events")
            return False
        envelope = {
            "version": 1,
            "instance": self.instance_id,
            "reason": str(reason)[:80],
            "revision": int(revision) if revision is not None else None,
            "published_at": time.time(),
        }
        try:
            client.publish(self.channel, json.dumps(envelope, separators=(",", ":")))
            return True
        except Exception as exc:
            self._client = None
            if self.require_redis:
                raise RuntimeError("Redis event publication failed") from exc
            return False

    @contextmanager
    def listener(self):
        """Yield a Redis PubSub listener, or None when optional Redis is absent."""
        client = self._connect()
        if client is None:
            if self.require_redis:
                raise RuntimeError("Redis is required for distributed stream events")
            yield None
            return
        pubsub = None
        try:
            pubsub = client.pubsub(ignore_subscribe_messages=True)
            pubsub.subscribe(self.channel)
        except Exception as exc:
            self._client = None
            if self.require_redis:
                raise RuntimeError("Redis event subscription failed") from exc
        if pubsub is None:
            yield None
            return
        try:
            yield pubsub
        finally:
            try:
                pubsub.close()
            except Exception:
                pass

    def receive(self, pubsub, timeout: float = 15):
        """Read one Pub/Sub message; degrade safely unless Redis is mandatory."""
        try:
            return pubsub.get_message(ignore_subscribe_messages=True, timeout=timeout)
        except Exception as exc:
            self._client = None
            if self.require_redis:
                raise RuntimeError("Redis event subscription was lost") from exc
            return None

    def health(self) -> dict:
        client = self._connect()
        if client is None:
            return {
                "backend": self.backend,
                "configured": bool(self.url),
                "ready": not self.require_redis,
                "required": self.require_redis,
                "channel": self.channel,
            }
        try:
            client.ping()
            return {"backend": "redis", "configured": True, "ready": True,
                    "required": self.require_redis, "channel": self.channel}
        except Exception:
            self._client = None
            return {"backend": self.backend, "configured": True,
                    "ready": not self.require_redis, "required": self.require_redis,
                    "channel": self.channel}
