package com.example.system_design.rate_limiting_algorithms.token_bucket;

public class Main {
   public static void main(String[] args) throws InterruptedException {
         TokenBucket    tokenBucket = new TokenBucket(10, 5);

         for (int i = 0; i < 15; i++) {
            System.out.println("Request: "+i+":" +(tokenBucket.tryConsume()?"accepted":"rejected"));

         }

         Thread.sleep(1000);
         System.out.println("\n After 1 second: ");
         
         for (int i = 0; i <= 7; i++) {
                 System.out.println("Request: "+i+":" +(tokenBucket.tryConsume()?"accepted":"rejected"));

         }

   } 
}
