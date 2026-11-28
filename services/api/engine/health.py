"""Per-provider health tracking for the FreeSportsDataEngine.

Every provider fetch that passes through the engine (see retry.py)
records its outcome here: last success, last failure, last error,
last latency and consecutive-failure count. Status is derived, never
stored, so it cannot drift from the evidence:

* ``unknown``  — no fetch recorded yet in this process.
* ``healthy``  — last fetch succeeded.
* ``degraded`` — 1-2 consecutive failures (last-known data is served).
* ``down``     — 3+ consecutive failures (engine keeps serving
  last-known data with its original ``updated_at``; nothing is
  presented as live).

An optional ``sink`` callable receives one event dict per recorded
outcome (``{'provider', 'ok', 'latency_ms', 'error', 'at'}``) so an
operator can persist health history — the gateway wires failures into
the canonical store's ``sync_run``/``sync_error`` tables. The sink is
best-effort: a failing sink never breaks a fetch.

State is in-process by design (the free deployment is a single
instance); the snapshot is exposed on /api/health as ``providers``.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable

DOWN_THRESHOLD = 3


class ProviderHealth:
    def __init__(self, sink: Callable[[dict], Any] | None = None,
                 clock: Callable[[], float] = time.time):
        self._sink = sink
        self._clock = clock
        self._lock = threading.RLock()
        self._state: dict[str, dict] = {}

    def _entry(self, provider: str) -> dict:
        return self._state.setdefault(provider, {
            'provider': provider, 'last_success_at': None,
            'last_failure_at': None, 'last_error': None,
            'last_latency_ms': None, 'consecutive_failures': 0,
            'successes': 0, 'failures': 0})

    def record_success(self, provider: str, latency_ms: float | None = None) -> None:
        now = self._clock()
        with self._lock:
            entry = self._entry(provider)
            entry['last_success_at'] = now
            entry['last_latency_ms'] = latency_ms
            entry['consecutive_failures'] = 0
            entry['successes'] += 1
        self._emit({'provider': provider, 'ok': True,
                    'latency_ms': latency_ms, 'error': None, 'at': now})

    def record_failure(self, provider: str, error: Any,
                       latency_ms: float | None = None) -> None:
        now = self._clock()
        message = f'{type(error).__name__}: {error}' if isinstance(error, BaseException) else str(error)
        with self._lock:
            entry = self._entry(provider)
            entry['last_failure_at'] = now
            entry['last_error'] = message
            entry['last_latency_ms'] = latency_ms
            entry['consecutive_failures'] += 1
            entry['failures'] += 1
        self._emit({'provider': provider, 'ok': False,
                    'latency_ms': latency_ms, 'error': message, 'at': now})

    def _emit(self, event: dict) -> None:
        if self._sink is None:
            return
        try:
            self._sink(event)
        except Exception:
            pass  # health persistence must never break a fetch

    def status(self, provider: str) -> str:
        with self._lock:
            entry = self._state.get(provider)
            if entry is None:
                return 'unknown'
            failures = entry['consecutive_failures']
            if failures >= DOWN_THRESHOLD:
                return 'down'
            if failures > 0:
                return 'degraded'
            return 'healthy' if entry['successes'] else 'unknown'

    def snapshot(self) -> dict:
        """JSON-safe per-provider health for /api/health and diagnostics."""
        with self._lock:
            providers = []
            for name in sorted(self._state):
                entry = dict(self._state[name])
                entry['status'] = self.status(name)
                if entry['last_success_at']:
                    entry['last_success_at'] = int(entry['last_success_at'])
                if entry['last_failure_at']:
                    entry['last_failure_at'] = int(entry['last_failure_at'])
                if entry['last_latency_ms'] is not None:
                    entry['last_latency_ms'] = round(entry['last_latency_ms'], 1)
                providers.append(entry)
            return {'providers': providers,
                    'down_threshold': DOWN_THRESHOLD}
