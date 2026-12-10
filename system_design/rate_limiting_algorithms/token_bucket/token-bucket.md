# Token Bucket Rate Limiting

## What it is

The token bucket is a rate-limiting algorithm that allows short bursts while
enforcing a long-term average request rate. It is the usual choice for API
gateways and per-user limits because it needs only two numbers and constant
memory per bucket.

## How it works

A bucket holds at most `capacity` tokens. Tokens are added continuously at
`refillRate` tokens per second (fractional tokens are allowed). Each request
tries to take one token:

1. Refill the bucket for the time elapsed since the last refill.
2. If at least one token is available, take it and allow the request.
3. Otherwise reject the request (or wait, in a blocking variant).

Refill on demand:

```
elapsedSeconds = (now - lastRefillTimestamp) / 1_000_000_000
currentTokens  = min(capacity, currentTokens + elapsedSeconds * refillRate)
lastRefillTimestamp = now
```

Admission:

```
refill()
if currentTokens >= 1:
    currentTokens -= 1
    return allow
return reject
```

The bucket starts full, so a fresh limiter immediately permits `capacity`
requests. After a quiet period the bucket is full again, which is why bursts
up to `capacity` are allowed.

## Intuition for the two parameters

- `capacity` is the maximum burst: how much unused allowance may accumulate.
- `refillRate` is the sustained rate: requests per second over time.

With `capacity = 10` and `refillRate = 5`:

- 15 immediate requests: the first 10 pass, the last 5 are rejected.
- After 1 idle second: 5 tokens are back, so the next 5 requests pass.

A large `capacity` absorbs spikes but lets a client burst harder; a small
`capacity` smooths traffic more aggressively.

## Complexity

- Time per request: `O(1)` — one timestamp read, one multiply, one comparison.
- Memory: `O(1)` per bucket (two numbers and a timestamp); no request history.
- No background thread is required with the lazy-refill approach: idle buckets
  cost nothing and are corrected the next time they are used.

## Trade-offs

| Algorithm | Memory | Boundary behavior | Notes |
|-----------|--------|-------------------|-------|
| Token bucket | `O(1)` | Smooth; bursts up to `capacity` | Allows bursts by design |
| Fixed window counter | `O(1)` | Up to 2x limit across a window boundary | Simplest to implement |
| Sliding window log | `O(requests)` | Exact | Expensive at high volume |
| Sliding window counter | `O(1)` | Approximate, small error | Good compromise |
| Leaky bucket | `O(queue)` | Constant output rate | Queues/delays instead of rejecting |

Token bucket answers "may this request proceed now?" rather than shaping
traffic into an even stream. If the goal is a strictly constant output rate,
use a leaky bucket or a queue.

## Notes on this implementation

`TokenBucket.java` implements the lazy-refill, non-blocking variant:
`tryConsume()` refills based on `System.nanoTime()` and consumes exactly one
token. It throws no exceptions and offers no waiting.

Limitations:

- **Not thread-safe as written.** `currentTokens` and `lastRefillTimestamp`
  are mutated without synchronization. For a shared limiter use one bucket per
  thread, make `refill()`/`tryConsume()` `synchronized`, or use an atomic
  compare-and-set loop. The lock must cover the refill and the subtraction
  together, otherwise two threads can spend the same token.
- **No blocking mode.** Callers that prefer to wait can retry, or add an
  `acquire(timeout)` that sleeps until `(1 - currentTokens) / refillRate`
  seconds have passed.
- **Clock choice.** `System.nanoTime()` is monotonic and unaffected by wall
  clock changes, which is the correct choice for measuring elapsed time.
  Do not replace it with `System.currentTimeMillis()`.

## Distributed deployments

One bucket limits one process. Behind `N` instances the effective global rate
is roughly `N * refillRate`, and bursts may be spread unevenly across nodes.
For a global limit, keep bucket state in a shared store such as Redis and
refill/consume atomically (for example a small Lua script). That adds a network
round trip and a hot key to every admission decision; per-node buckets are
cheaper and usually sufficient for coarse protection.

## Example

`Main.java` runs a bucket with `capacity = 10` and `refillRate = 5`:

```java
TokenBucket bucket = new TokenBucket(10, 5);

for (int i = 0; i < 15; i++) {
    System.out.println(bucket.tryConsume() ? "accepted" : "rejected");
}

Thread.sleep(1000); // refills 5 tokens

for (int i = 0; i < 7; i++) {
    System.out.println(bucket.tryConsume() ? "accepted" : "rejected");
}
```

First loop: 10 accepted, 5 rejected. Second loop: 5 accepted, 2 rejected.
