package com.example.system_design.rate_limiting_algorithms.token_bucket;

public class TokenBucket {
    private static final double NANOS_PER_SECONDS = 1_000_000_000.0;

    private final int capacity;
    private final double refillRate;

    private double currentTokens;
    private long lastRefillTimestamp;

    public TokenBucket(int capacity, double refillRate) {

        this.capacity = capacity;
        this.refillRate = refillRate;
        this.currentTokens = capacity;
        this.lastRefillTimestamp = System.nanoTime();
    }

    private void refill() {
        long currentTimestamp = System.nanoTime();

        double elpasedTime = (currentTimestamp - lastRefillTimestamp) / NANOS_PER_SECONDS;

        double generatedTokens = elpasedTime * refillRate;

        currentTokens = Math.min(capacity, currentTokens + generatedTokens);
        lastRefillTimestamp = currentTimestamp;
    }

    public boolean tryConsume() {
        refill();

        if (currentTokens >= 1) {
            currentTokens--;
            return true;
        }
        return false;

    }


    
}
