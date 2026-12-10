"""Tests for the token-bucket rate limiter."""

from __future__ import annotations

import threading
import unittest

from system_design.rate_limiting_algorithms.token_bucket import TokenBucket


class FakeClock:
    """Deterministic, thread-safe clock for tests."""

    def __init__(self) -> None:
        self.now = 0.0
        self._lock = threading.Lock()

    def __call__(self) -> float:
        with self._lock:
            return self.now

    def advance(self, seconds: float) -> None:
        with self._lock:
            self.now += seconds


class FakeSleeper:
    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock

    def __call__(self, seconds: float) -> None:
        self.clock.advance(seconds)


class TokenBucketTests(unittest.TestCase):
    def make_bucket(self, capacity: float = 5, rate: float = 1, initial: float | None = None):
        clock = FakeClock()
        sleeper = FakeSleeper(clock)
        bucket = TokenBucket(capacity, rate, initial_tokens=initial, clock=clock, sleep=sleeper)
        return bucket, clock

    def test_burst_is_limited_to_capacity(self):
        bucket, _ = self.make_bucket(capacity=5, rate=1)
        for _ in range(5):
            self.assertTrue(bucket.try_acquire())
        self.assertFalse(bucket.try_acquire())

    def test_refill_over_time(self):
        bucket, clock = self.make_bucket(capacity=5, rate=1, initial=0)
        self.assertFalse(bucket.try_acquire())
        clock.advance(2.5)
        self.assertTrue(bucket.try_acquire())
        self.assertTrue(bucket.try_acquire())
        self.assertFalse(bucket.try_acquire())

    def test_tokens_never_exceed_capacity(self):
        bucket, clock = self.make_bucket(capacity=5, rate=1, initial=0)
        clock.advance(1000)
        self.assertEqual(bucket.tokens(), 5)

    def test_partial_token_request(self):
        bucket, clock = self.make_bucket(capacity=10, rate=1, initial=0)
        clock.advance(5)
        self.assertTrue(bucket.try_acquire(tokens=4))
        self.assertFalse(bucket.try_acquire(tokens=4))
        self.assertAlmostEqual(bucket.tokens(), 1)

    def test_request_larger_than_capacity_is_rejected(self):
        bucket, _ = self.make_bucket(capacity=5, rate=1)
        self.assertFalse(bucket.try_acquire(tokens=6))
        with self.assertRaises(ValueError):
            bucket.acquire(tokens=6)

    def test_initial_tokens(self):
        bucket, _ = self.make_bucket(capacity=5, rate=1, initial=2)
        self.assertEqual(bucket.tokens(), 2)
        for _ in range(2):
            self.assertTrue(bucket.try_acquire())
        self.assertFalse(bucket.try_acquire())

    def test_invalid_construction(self):
        with self.assertRaises(ValueError):
            TokenBucket(0, 1)
        with self.assertRaises(ValueError):
            TokenBucket(1, 0)
        with self.assertRaises(ValueError):
            TokenBucket(1, 1, initial_tokens=-0.1)
        with self.assertRaises(ValueError):
            TokenBucket(1, 1, initial_tokens=1.5)
        with self.assertRaises(ValueError):
            TokenBucket(float("inf"), 1)
        with self.assertRaises(ValueError):
            TokenBucket(1, float("nan"))

    def test_invalid_token_requests(self):
        bucket, _ = self.make_bucket()
        for bad in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                bucket.try_acquire(tokens=bad)
            with self.assertRaises(ValueError):
                bucket.acquire(tokens=bad)

    def test_acquire_waits_for_refill(self):
        bucket, clock = self.make_bucket(capacity=1, rate=10, initial=0)
        self.assertTrue(bucket.acquire(timeout=1))
        self.assertEqual(clock.now, 0.1)

    def test_acquire_returns_false_on_timeout(self):
        bucket, clock = self.make_bucket(capacity=1, rate=0.1, initial=0)
        self.assertFalse(bucket.acquire(timeout=0.5))
        self.assertEqual(clock.now, 0.5)

    def test_acquire_with_zero_timeout_is_non_blocking(self):
        bucket, clock = self.make_bucket(capacity=1, rate=1, initial=0)
        self.assertFalse(bucket.acquire(timeout=0))
        self.assertEqual(clock.now, 0.0)
        clock.advance(0.5)
        self.assertTrue(bucket.try_acquire(tokens=0.5))

    def test_concurrent_acquires_do_not_over_admit(self):
        bucket, _ = self.make_bucket(capacity=100, rate=1, initial=100)
        successes = []
        lock = threading.Lock()

        def worker():
            for _ in range(10):
                if bucket.try_acquire():
                    with lock:
                        successes.append(1)

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(len(successes), 100)
        self.assertEqual(bucket.tokens(), 0)


if __name__ == "__main__":
    unittest.main()
