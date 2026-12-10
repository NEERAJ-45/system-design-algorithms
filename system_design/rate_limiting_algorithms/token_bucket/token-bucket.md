# **Token Bucket Algorithm — Technical Documentation**

## **1. Overview**

The Token Bucket Algorithm is a rate-limiting algorithm that controls the rate at which requests are processed while allowing controlled bursts of traffic.

It maintains a logical bucket containing tokens. Each incoming request must consume a specified number of tokens before being allowed to proceed.

Tokens are replenished at a configured rate, and the bucket cannot store more than its maximum capacity.

## **2. Problem statement**

Real-world API traffic is bursty rather than uniform. Strict rate limiting can reject legitimate traffic spikes even when the underlying infrastructure has sufficient capacity to handle them.

Token Bucket solves this problem by allowing unused request permissions to accumulate up to a configured capacity.

Its two primary objectives are:

- Allow controlled short-term traffic bursts.
- Enforce a sustainable long-term request rate.

## **3. Key parameters**

| Parameter             | Data type | Description                                |
| --------------------- | --------- | ------------------------------------------ |
| `capacity`            | `int`     | Maximum tokens the bucket can hold         |
| `refillRate`          | `double`  | Number of tokens generated per second      |
| `currentTokens`       | `double`  | Currently available tokens                 |
| `lastRefillTimestamp` | `long`    | Timestamp of the last refill calculation   |
| `requiredTokens`      | `int`     | Number of tokens required by a request     |
| `NANOS_PER_SECOND`    | `double`  | Nanoseconds-to-seconds conversion constant |

### **Capacity vs refill rate**

Capacity determines the maximum instantaneous burst allowance.

Refill rate determines the sustainable long-term request rate.

For example, a bucket with a capacity of 20 and a refill rate of 5 tokens/sec can accept 20 simultaneous unit-cost requests when full, but can sustain only 5 requests/sec indefinitely.

## **4. Internal working**

![Token bucket internal working](../../../assets/bucket-list/download.svg)

## **5. Mathematical formulation**

### **Calculate elapsed time**

```
elapsedTime = (currentTimestamp - lastRefillTimestamp)
              / NANOS_PER_SECOND
```

Converts elapsed nanoseconds into seconds.

### **Calculate generated tokens**

```
generatedTokens = refillRate × elapsedTime
```

Determines how many tokens have accumulated since the previous refill.

### **Refill the bucket**

```
currentTokens = min(capacity, currentTokens + generatedTokens)
```

Prevents the token count from exceeding the maximum bucket capacity.

### **Consume tokens**

```
currentTokens = currentTokens - requiredTokens
```

Executed only when sufficient tokens are available.

## **6. Lazy refill mechanism**

Instead of using a background scheduler to continuously generate tokens, lazy refill calculates accumulated tokens whenever a request arrives.

The bucket maintains its current token balance and last refill timestamp.

When a request arrives, the algorithm calculates the elapsed time, generates the accumulated tokens, updates the timestamp and evaluates the request.

### **Benefits**

- No background scheduler.
- No unnecessary computation for inactive users.
- Constant-time refill calculation.
- Equivalent token availability to continuous refill.

## **7. Java implementation**

### **TokenBucket.java**

```
public class TokenBucket {

    private static final double NANOS_PER_SECOND = 1_000_000_000.0;

    private final int capacity;
    private final double refillRate;

    private double currentTokens;
    private long lastRefillTimestamp;

    public TokenBucket(int capacity, double refillRate) {

        if (capacity <= 0 ||
                !Double.isFinite(refillRate) ||
                refillRate <= 0) {
            throw new IllegalArgumentException(
                    "Capacity and refill rate must be positive"
            );
        }

        this.capacity = capacity;
        this.refillRate = refillRate;
        this.currentTokens = capacity;
        this.lastRefillTimestamp = System.nanoTime();
    }

    private void refill() {

        long currentTimestamp = System.nanoTime();

        double elapsedTime =
                (currentTimestamp - lastRefillTimestamp)
                        / NANOS_PER_SECOND;

        double generatedTokens = refillRate * elapsedTime;

        currentTokens = Math.min(
                capacity,
                currentTokens + generatedTokens
        );

        lastRefillTimestamp = currentTimestamp;
    }

    public boolean tryConsume(int requiredTokens) {

        if (requiredTokens <= 0 || requiredTokens > capacity) {
            throw new IllegalArgumentException(
                    "Invalid required token count"
            );
        }

        refill();

        if (currentTokens >= requiredTokens) {
            currentTokens -= requiredTokens;
            return true;
        }

        return false;
    }
}
```

## **8. Method documentation**

| Method              | Responsibility                                              |
| ------------------- | ----------------------------------------------------------- |
| `TokenBucket()`     | Initializes configuration and bucket state                  |
| `refill()`          | Calculates and accumulates generated tokens                 |
| `tryConsume()`      | Validates, refills, checks and consumes required tokens     |
| `System.nanoTime()` | Provides a monotonic time source for measuring elapsed time |
| `Math.min()`        | Enforces the maximum bucket capacity                        |

### **Why use double for currentTokens?**

Tokens may accumulate fractionally.

```
refillRate = 5 tokens/sec
elapsedTime = 0.1 seconds

generatedTokens = 5 × 0.1
                = 0.5 tokens
```

Using an integer would discard fractional tokens and potentially cause incorrect refill behaviour.

### **Why use System.nanoTime()?**

`System.nanoTime()` is designed for measuring elapsed time. Unlike `System.currentTimeMillis()`, it is not affected by wall-clock adjustments.

### **Why use a named constant?**

```
private static final double NANOS_PER_SECOND = 1_000_000_000.0;
```

Eliminates magic numbers and makes the conversion self-documenting.

## **9. Weighted token consumption**

Token Bucket does not require every request to consume exactly one token.

Different operations can have different costs depending on their computational expense or business requirements.

| Operation                   | Required tokens |
| --------------------------- | --------------- |
| Balance enquiry             | 1               |
| Payment transaction         | 3               |
| Report generation           | 5               |
| Bulk transaction processing | 10              |

```
TokenBucket bucket = new TokenBucket(20, 5);

bucket.tryConsume(1);
bucket.tryConsume(3);
bucket.tryConsume(5);
bucket.tryConsume(10);
```

These are illustrative token costs, not standardized banking limits.

## **10. Dry run**

**Configuration:** Capacity = 10, refill rate = 5 tokens/sec, request cost = 1 token.

| Time | Requests | Tokens after refill | Accepted | Rejected | Remaining |
| ---- | -------- | ------------------- | -------- | -------- | --------- |
| 0s   | 8        | 10                  | 8        | 0        | 2         |
| 1s   | 9        | 7                   | 7        | 2        | 0         |
| 2s   | 3        | 5                   | 3        | 0        | 2         |
| 4s   | 12       | 10                  | 10       | 2        | 0         |
| 5s   | 4        | 5                   | 4        | 0        | 1         |

## **11. Token Bucket vs Leaky Bucket**

| Characteristic    | Token Bucket             | Leaky Bucket (queue-based) |
| ----------------- | ------------------------ | -------------------------- |
| Burst traffic     | Allowed within capacity  | Smoothed                   |
| Output rate       | Variable                 | Generally constant         |
| Bucket stores     | Tokens                   | Requests or packets        |
| Unused allowance  | Accumulated              | Not accumulated as tokens  |
| Primary objective | Rate limiting            | Traffic shaping            |
| Flexibility       | Higher burst flexibility | Predictable output rate    |

## **12. Real-world applications**

| Technology                | Usage                                 |
| ------------------------- | ------------------------------------- |
| AWS API Gateway           | API request throttling                |
| Spring Cloud Gateway      | Redis-based API rate limiting         |
| Envoy Proxy               | Local HTTP rate limiting              |
| Linux Token Bucket Filter | Network traffic shaping               |
| Routers and switches      | QoS and bandwidth management          |
| Bucket4j                  | Java-based token bucket rate limiting |

## **13. Advantages**

- Supports controlled burst traffic.
- Enforces long-term average request rates.
- Supports weighted request consumption.
- Requires minimal memory per bucket.
- Provides efficient lazy refill.
- Allows independent configuration of burst capacity and refill rate.

## **14. Limitations**

- Bursts can still overload downstream services.
- Incorrect configuration can cause excessive throttling.
- Concurrent requests require atomic state management.
- Independent in-memory buckets cannot enforce a shared limit across multiple application instances.
- Rate limiting does not replace concurrency limiting or backpressure.
- Floating-point arithmetic can introduce minor precision errors.

## **15. Complexity analysis**

| Operation                       | Complexity |
| ------------------------------- | ---------- |
| Bucket initialization           | O(1)       |
| Token refill                    | O(1)       |
| Token availability check        | O(1)       |
| Token consumption               | O(1)       |
| Space per bucket                | O(1)       |
| Space for N independent buckets | O(N)       |

## **16. Current implementation scope**

Core Token Bucket algorithm

Lazy refill mechanism

Fractional token preservation

Weighted token consumption

Input validation

Thread safety

Per-user bucket management

Distributed state using Redis

Atomic execution using Lua scripts

Spring Boot integration

The current implementation is intentionally single-threaded. It demonstrates the complete fundamental Token Bucket Algorithm but is not safe for concurrent production workloads. Constructor and request-cost validation have been added to prevent invalid configurations.

## **17. Interview-ready definition**

The Token Bucket Algorithm is a rate-limiting mechanism that maintains a bounded collection of tokens replenished at a configured rate. Incoming requests consume tokens according to their assigned cost and are rejected or delayed when insufficient tokens are available. It supports controlled bursts while enforcing a sustainable long-term average request rate. Lazy refill enables efficient implementation without background scheduling by calculating accumulated tokens only when requests arrive.