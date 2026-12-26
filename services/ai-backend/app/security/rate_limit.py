"""Sliding-window rate limiter protocol and thread-safe in-memory implementation."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """Outcome of checking a rate-limit bucket."""

    allowed: bool
    remaining: int
    retry_after_seconds: int


class RateLimiter(Protocol):
    """Protocol for pluggable rate limit backends (in-memory, Redis, Upstash)."""

    def check(self, key: str, *, limit: int, window_seconds: int) -> RateLimitResult: ...


class InMemorySlidingWindowRateLimiter:
    """Single-instance sliding-window rate limiter for local/MVP deployments."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}

    def check(self, key: str, *, limit: int, window_seconds: int) -> RateLimitResult:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._events.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                oldest = bucket[0]
                retry_after = max(1, math.ceil((oldest + window_seconds) - now))
                return RateLimitResult(allowed=False, remaining=0, retry_after_seconds=retry_after)
            bucket.append(now)
            remaining = max(0, limit - len(bucket))
            return RateLimitResult(allowed=True, remaining=remaining, retry_after_seconds=0)

    def reset(self) -> None:
        """Reset all rate-limit buckets (useful in tests)."""
        with self._lock:
            self._events.clear()
