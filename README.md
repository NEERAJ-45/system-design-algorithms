# System Design Algorithms

Reference implementations of classic system design algorithms, organized by
problem area. Each algorithm lives in its own module with tests and notes on
trade-offs.

```
system_design/
|- rate_limiting_algorithms/
|  '- token_bucket.py
'- __init__.py
tests/
'- test_token_bucket.py
```

## Implemented

### Rate limiting

| Algorithm | Module | Status |
|-----------|--------|--------|
| Token bucket | `system_design.rate_limiting_algorithms.token_bucket` | done |

## Token bucket

A token bucket holds at most `capacity` tokens and refills at `refill_rate`
tokens per second. A request costs one or more tokens:

- while the bucket has enough tokens the request passes (so bursts up to
  `capacity` are allowed);
- when it is empty the request is rejected (`try_acquire`) or waits until
  enough tokens accumulate (`acquire`).

Per request the work is `O(1)` time and `O(1)` memory; no history of past
requests is stored. The lock makes the bucket safe to share between threads.

```python
from system_design.rate_limiting_algorithms.token_bucket import TokenBucket

bucket = TokenBucket(capacity=20, refill_rate=5)  # burst 20, then 5 req/s

if bucket.try_acquire():
    handle_request()
else:
    reject_with_429()

# Or block until a token is available:
bucket.acquire(timeout=2.0)
```

Two independent knobs make token bucket convenient as an API limiter:
`capacity` controls how much burst you tolerate and `refill_rate` controls the
sustained rate. A smaller `capacity` smooths traffic; a larger one absorbs
spikes.

### Distributed deployments

This implementation is per process. With `N` instances behind a load balancer
the effective global rate is roughly `N * refill_rate` and bursts can land on
different nodes. If the limit must be global, keep the bucket state in a shared
store (for example Redis) and update it atomically, or use a fixed-window /
sliding-window counter with a server-side script. That adds a network round
trip and a hot key to every admission decision; local buckets are cheaper and
usually right for coarse per-node protection.

## Running the tests

Requires Python 3.10+ and no third-party packages.

```bash
python -m unittest discover -s tests -v
```
