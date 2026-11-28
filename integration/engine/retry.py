"""Retry with exponential backoff for engine provider fetches.

Provider modules keep their own transport discipline (bounded
timeouts, response-size caps, and ESPN's small built-in retry). This
wrapper is the engine-level policy applied uniformly to every fetch
that crosses the facade: up to ``retries`` additional attempts with
exponential backoff (``base_delay`` doubling, capped at
``max_delay``, plus a small jitter), latency measured per attempt and
the final outcome recorded into ProviderHealth. The last exception is
re-raised unchanged so callers keep their existing error handling
(the gateway's standings fallback, the news per-league failure count).

``sleep`` and ``jitter`` are injectable so tests can assert the exact
backoff schedule without waiting.
"""
from __future__ import annotations

import random
import time
from typing import Any, Callable, TypeVar

T = TypeVar('T')


def backoff_delay(attempt: int, base_delay: float = 0.25,
                  max_delay: float = 4.0, jitter: float = 0.0) -> float:
    """Delay before retry ``attempt`` (0-based): base * 2**attempt, capped."""
    return min(max_delay, base_delay * (2 ** attempt)) + jitter


def call_with_retry(fn: Callable[[], T], *, provider: str | None = None,
                    retries: int = 2, base_delay: float = 0.25,
                    max_delay: float = 4.0,
                    sleep: Callable[[float], Any] = time.sleep,
                    clock: Callable[[], float] = time.monotonic,
                    jitter: Callable[[], float] | None = None,
                    health: Any = None) -> T:
    """Call ``fn`` with retries; record latency/outcome into ``health``.

    Total attempts = retries + 1. Only exceptions trigger a retry —
    a returned value (even an empty list) is a success.
    """
    jitter_fn = jitter if jitter is not None else (lambda: random.uniform(0, 0.05))
    last_error: BaseException | None = None
    for attempt in range(max(0, retries) + 1):
        started = clock()
        try:
            result = fn()
        except Exception as exc:
            latency_ms = (clock() - started) * 1000.0
            last_error = exc
            if attempt >= retries:
                if health is not None and provider:
                    health.record_failure(provider, exc, latency_ms)
                raise
            sleep(backoff_delay(attempt, base_delay, max_delay, jitter_fn()))
            continue
        if health is not None and provider:
            health.record_success(provider, (clock() - started) * 1000.0)
        return result
    raise last_error or RuntimeError('call_with_retry: no attempt made')
