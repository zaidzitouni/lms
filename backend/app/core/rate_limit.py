"""A small in-memory sliding-window rate limiter.

Used to slow down password guessing on the login and password-reset
endpoints. Attempts are counted per key (for example ``"login:email:..."``
and ``"login:ip:..."``) inside a moving time window.

Scope and limits
    State lives in the memory of one process. That is adequate for a single
    API instance, which is the development and pilot set-up. With several
    instances, each enforces its own limit; a shared store (Redis) would then
    implement the same three methods.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class SlidingWindowLimiter:
    max_attempts: int
    window_seconds: float
    clock: Callable[[], float] = time.monotonic  # injectable for tests
    _attempts: dict[str, deque[float]] = field(default_factory=dict, repr=False)

    def _recent(self, key: str, now: float) -> deque[float]:
        """Attempts of ``key`` still inside the window (expired ones are dropped)."""
        attempts = self._attempts.get(key)
        if attempts is None:
            return deque()
        while attempts and attempts[0] <= now - self.window_seconds:
            attempts.popleft()
        if not attempts:
            del self._attempts[key]  # memory stays bounded by active keys
        return attempts

    def retry_after(self, *keys: str) -> int | None:
        """Seconds to wait if any key has reached its limit, else ``None``."""
        now = self.clock()
        waits = [
            attempts[0] + self.window_seconds - now
            for key in keys
            if len(attempts := self._recent(key, now)) >= self.max_attempts
        ]
        return max(1, round(max(waits))) if waits else None

    def record(self, *keys: str) -> None:
        """Count one attempt for each key (typically after a failure)."""
        now = self.clock()
        for key in keys:
            self._recent(key, now)
            self._attempts.setdefault(key, deque()).append(now)

    def reset(self, *keys: str) -> None:
        """Forget the attempts of ``keys`` (typically after a success)."""
        for key in keys:
            self._attempts.pop(key, None)
