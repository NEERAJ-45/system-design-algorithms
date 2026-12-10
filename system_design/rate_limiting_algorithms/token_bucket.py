"""Token-bucket rate limiter.

The token bucket permits bursts up to ``capacity`` while enforcing an average
rate of ``refill_rate`` tokens per second. Each request removes one (or more)
tokens; when the bucket is empty the request is rejected or made to wait.

This implementation is thread-safe, uses monotonic time by default, and lets
tests inject a deterministic clock and sleeper.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable

__all__ = ["TokenBucket"]


class TokenBucket:
    """A thread-safe token bucket.

    Args:
        capacity: Maximum tokens the bucket can hold (maximum burst).
        refill_rate: Tokens added per second.
        initial_tokens: Starting token count; defaults to ``capacity``.
            Must be between ``0`` and ``capacity``.
        clock: Monotonic time source in seconds.
        sleep: Blocking sleep function used by :meth:`acquire`.

    Example:
        >>> bucket = TokenBucket(capacity=10, refill_rate=2)
        >>> bucket.try_acquire()          # 10 immediate requests are allowed
        True
        >>> bucket.try_acquire(tokens=10) # remaining capacity is only 9
        False
    """

    __slots__ = ("_capacity", "_refill_rate", "_tokens", "_last", "_clock", "_sleep", "_lock")

    def __init__(
        self,
        capacity: float,
        refill_rate: float,
        *,
        initial_tokens: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not math.isfinite(capacity) or capacity <= 0:
            raise ValueError("capacity must be a finite number > 0")
        if not math.isfinite(refill_rate) or refill_rate <= 0:
            raise ValueError("refill_rate must be a finite number > 0")
        tokens = capacity if initial_tokens is None else initial_tokens
        if not math.isfinite(tokens) or not 0 <= tokens <= capacity:
            raise ValueError("initial_tokens must be between 0 and capacity")

        self._capacity = float(capacity)
        self._refill_rate = float(refill_rate)
        self._tokens = float(tokens)
        self._clock = clock
        self._sleep = sleep
        self._last = clock()
        self._lock = threading.Lock()

    @property
    def capacity(self) -> float:
        """Maximum burst size."""
        return self._capacity

    @property
    def refill_rate(self) -> float:
        """Tokens added per second."""
        return self._refill_rate

    def _refill_locked(self) -> None:
        """Add tokens for elapsed time. Caller must hold ``_lock``."""
        now = self._clock()
        elapsed = now - self._last
        if elapsed <= 0:
            return
        self._tokens = min(self._capacity, self._tokens + elapsed * self._refill_rate)
        self._last = now

    @staticmethod
    def _validate_request(tokens: float) -> None:
        if not math.isfinite(tokens) or tokens <= 0:
            raise ValueError("tokens must be a finite number > 0")

    def tokens(self) -> float:
        """Return the current token count (refilled to ``now``)."""
        with self._lock:
            self._refill_locked()
            return self._tokens

    def try_acquire(self, tokens: float = 1.0) -> bool:
        """Take ``tokens`` if available without waiting.

        Returns:
            ``True`` if the tokens were taken, ``False`` otherwise. A request
            larger than ``capacity`` can never succeed and returns ``False``.
        """
        self._validate_request(tokens)
        if tokens > self._capacity:
            return False
        with self._lock:
            self._refill_locked()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False

    def acquire(self, tokens: float = 1.0, *, timeout: float | None = None) -> bool:
        """Block until ``tokens`` are available, or until ``timeout`` expires.

        Args:
            tokens: Tokens to consume.
            timeout: Maximum seconds to wait. ``None`` waits indefinitely.
                ``0`` behaves like :meth:`try_acquire`.

        Returns:
            ``True`` if the tokens were taken, ``False`` if the timeout expired.

        Raises:
            ValueError: If ``tokens`` exceeds ``capacity`` (it could never be
                satisfied) or ``timeout`` is negative.
        """
        self._validate_request(tokens)
        if tokens > self._capacity:
            raise ValueError("tokens must be <= capacity")
        if timeout is not None and (not math.isfinite(timeout) or timeout < 0):
            raise ValueError("timeout must be a finite number >= 0")

        deadline = None if timeout is None else self._clock() + timeout
        while True:
            with self._lock:
                self._refill_locked()
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return True
                wait = (tokens - self._tokens) / self._refill_rate

            if deadline is not None:
                remaining = deadline - self._clock()
                if remaining <= 0:
                    return False
                wait = min(wait, remaining)
            self._sleep(max(wait, 0.0))
