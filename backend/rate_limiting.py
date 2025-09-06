"""
Rate Limiting Middleware for API Protection
Implements Redis-based rate limiting with multiple strategies
"""

import time
import json
import hashlib
from typing import Dict, Optional, Tuple, Callable
from fastapi import Request, Response, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import redis.asyncio as redis
import os
from datetime import datetime, timedelta
import asyncio
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)

class RateLimitStrategy:
    """Base class for rate limiting strategies"""
    
    def __init__(self, requests: int, window: int):
        self.requests = requests
        self.window = window  # in seconds
    
    async def is_allowed(self, key: str, redis_client: redis.Redis) -> Tuple[bool, Dict]:
        """Check if request is allowed"""
        raise NotImplementedError

class TokenBucketStrategy(RateLimitStrategy):
    """Token bucket algorithm for rate limiting"""
    
    async def is_allowed(self, key: str, redis_client: redis.Redis) -> Tuple[bool, Dict]:
        bucket_key = f"rate_limit:token_bucket:{key}"
        current_time = time.time()
        
        # Get current bucket state
        bucket_data = await redis_client.get(bucket_key)
        
        if bucket_data:
            bucket = json.loads(bucket_data)
            tokens = bucket['tokens']
            last_refill = bucket['last_refill']
            
            # Refill tokens based on time passed
            time_passed = current_time - last_refill
            tokens_to_add = (time_passed / self.window) * self.requests
            tokens = min(self.requests, tokens + tokens_to_add)
        else:
            tokens = self.requests
            last_refill = current_time
        
        if tokens >= 1:
            # Consume a token
            tokens -= 1
            bucket = {
                'tokens': tokens,
                'last_refill': current_time
            }
            await redis_client.setex(
                bucket_key,
                self.window,
                json.dumps(bucket)
            )
            
            return True, {
                'tokens_remaining': int(tokens),
                'reset_time': current_time + self.window
            }
        else:
            return False, {
                'tokens_remaining': 0,
                'reset_time': current_time + self.window,
                'retry_after': self.window / self.requests
            }

class SlidingWindowStrategy(RateLimitStrategy):
    """Sliding window algorithm for rate limiting"""
    
    async def is_allowed(self, key: str, redis_client: redis.Redis) -> Tuple[bool, Dict]:
        window_key = f"rate_limit:sliding:{key}"
        current_time = time.time()
        window_start = current_time - self.window
        
        # Remove old entries
        await redis_client.zremrangebyscore(window_key, 0, window_start)
        
        # Count requests in current window
        request_count = await redis_client.zcard(window_key)
        
        if request_count < self.requests:
            # Add current request
            await redis_client.zadd(window_key, {str(current_time): current_time})
            await redis_client.expire(window_key, self.window)
            
            return True, {
                'requests_remaining': self.requests - request_count - 1,
                'window_seconds': self.window
            }
        else:
            # Get oldest request time
            oldest = await redis_client.zrange(window_key, 0, 0, withscores=True)
            if oldest:
                retry_after = self.window - (current_time - oldest[0][1])
            else:
                retry_after = self.window
            
            return False, {
                'requests_remaining': 0,
                'retry_after': retry_after
            }

class LeakyBucketStrategy(RateLimitStrategy):
    """Leaky bucket algorithm for rate limiting"""
    
    def __init__(self, requests: int, window: int, leak_rate: Optional[float] = None):
        super().__init__(requests, window)
        self.leak_rate = leak_rate or (requests / window)  # requests per second
    
    async def is_allowed(self, key: str, redis_client: redis.Redis) -> Tuple[bool, Dict]:
        bucket_key = f"rate_limit:leaky:{key}"
        current_time = time.time()
        
        # Get current bucket state
        bucket_data = await redis_client.get(bucket_key)
        
        if bucket_data:
            bucket = json.loads(bucket_data)
            level = bucket['level']
            last_leak = bucket['last_leak']
            
            # Leak water based on time passed
            time_passed = current_time - last_leak
            leak_amount = time_passed * self.leak_rate
            level = max(0, level - leak_amount)
        else:
            level = 0
            last_leak = current_time
        
        if level < self.requests:
            # Add water (request)
            level += 1
            bucket = {
                'level': level,
                'last_leak': current_time
            }
            await redis_client.setex(
                bucket_key,
                self.window,
                json.dumps(bucket)
            )
            
            return True, {
                'capacity_remaining': self.requests - level,
                'leak_rate': self.leak_rate
            }
        else:
            retry_after = (level - self.requests + 1) / self.leak_rate
            
            return False, {
                'capacity_remaining': 0,
                'retry_after': retry_after
            }

class RateLimiter:
    """Main rate limiter class"""
    
    def __init__(self):
        self.redis_client = None
        self.local_cache = defaultdict(lambda: defaultdict(int))
        self.cache_ttl = 1  # Local cache TTL in seconds
        self.last_cache_clear = time.time()
        
        # Define rate limits for different endpoints
        self.endpoint_limits = {
            # Auth endpoints - stricter limits
            '/auth/login': TokenBucketStrategy(5, 60),  # 5 requests per minute
            '/auth/register': TokenBucketStrategy(3, 60),  # 3 requests per minute
            '/auth/password/reset': TokenBucketStrategy(3, 300),  # 3 requests per 5 minutes
            
            # File operations - moderate limits
            '/upload': LeakyBucketStrategy(10, 60),  # 10 uploads per minute
            '/ingest': LeakyBucketStrategy(20, 60),  # 20 ingestions per minute
            
            # Search and chat - higher limits
            '/chat': SlidingWindowStrategy(30, 60),  # 30 requests per minute
            '/search': SlidingWindowStrategy(60, 60),  # 60 searches per minute
            
            # Default for all other endpoints
            'default': TokenBucketStrategy(100, 60)  # 100 requests per minute
        }
        
        # User tier limits (can be customized based on subscription)
        self.user_tiers = {
            'free': 1.0,      # 100% of base rate
            'basic': 2.0,     # 200% of base rate
            'premium': 5.0,   # 500% of base rate
            'enterprise': 10.0  # 1000% of base rate
        }
    
    async def initialize(self):
        """Initialize Redis connection"""
        try:
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
            self.redis_client = await redis.from_url(redis_url)
            await self.redis_client.ping()
            logger.info("Rate limiter initialized with Redis")
        except Exception as e:
            logger.warning(f"Redis not available for rate limiting: {e}")
            logger.info("Using local memory for rate limiting (not recommended for production)")
    
    async def close(self):
        """Close Redis connection"""
        if self.redis_client:
            await self.redis_client.close()
    
    def get_client_id(self, request: Request) -> str:
        """Get unique client identifier"""
        # Try to get user ID from request state (set by auth middleware)
        if hasattr(request.state, 'user_id'):
            return f"user:{request.state.user_id}"
        
        # Fall back to IP address
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            client_ip = forwarded_for.split(",")[0].strip()
        else:
            client_ip = request.client.host if request.client else "unknown"
        
        return f"ip:{client_ip}"
    
    def get_user_tier(self, request: Request) -> str:
        """Get user tier for rate limit multiplier"""
        if hasattr(request.state, 'user_tier'):
            return request.state.user_tier
        return 'free'
    
    def get_rate_limit_strategy(self, path: str) -> RateLimitStrategy:
        """Get appropriate rate limit strategy for endpoint"""
        # Check specific endpoint limits
        for endpoint, strategy in self.endpoint_limits.items():
            if endpoint != 'default' and path.startswith(endpoint):
                return strategy
        
        return self.endpoint_limits['default']
    
    async def check_rate_limit_redis(
        self,
        client_id: str,
        strategy: RateLimitStrategy,
        tier_multiplier: float
    ) -> Tuple[bool, Dict]:
        """Check rate limit using Redis"""
        # Adjust limits based on user tier
        adjusted_strategy = type(strategy)(
            int(strategy.requests * tier_multiplier),
            strategy.window
        )
        
        if hasattr(strategy, 'leak_rate'):
            adjusted_strategy.leak_rate = strategy.leak_rate * tier_multiplier
        
        return await adjusted_strategy.is_allowed(client_id, self.redis_client)
    
    def check_rate_limit_local(
        self,
        client_id: str,
        strategy: RateLimitStrategy,
        tier_multiplier: float
    ) -> Tuple[bool, Dict]:
        """Fallback local rate limiting when Redis is not available"""
        current_time = time.time()
        
        # Clear old cache entries periodically
        if current_time - self.last_cache_clear > self.cache_ttl:
            self.local_cache.clear()
            self.last_cache_clear = current_time
        
        window_key = f"{client_id}:{strategy.window}"
        request_count = self.local_cache[window_key]['count']
        window_start = self.local_cache[window_key].get('start', current_time)
        
        # Reset window if expired
        if current_time - window_start > strategy.window:
            self.local_cache[window_key] = {'count': 0, 'start': current_time}
            request_count = 0
        
        adjusted_limit = int(strategy.requests * tier_multiplier)
        
        if request_count < adjusted_limit:
            self.local_cache[window_key]['count'] += 1
            return True, {
                'requests_remaining': adjusted_limit - request_count - 1,
                'window_seconds': strategy.window
            }
        else:
            retry_after = strategy.window - (current_time - window_start)
            return False, {
                'requests_remaining': 0,
                'retry_after': retry_after
            }
    
    async def check_rate_limit(self, request: Request) -> Tuple[bool, Dict]:
        """Main rate limit check"""
        client_id = self.get_client_id(request)
        user_tier = self.get_user_tier(request)
        tier_multiplier = self.user_tiers.get(user_tier, 1.0)
        
        path = str(request.url.path)
        strategy = self.get_rate_limit_strategy(path)
        
        if self.redis_client:
            try:
                return await self.check_rate_limit_redis(
                    client_id, strategy, tier_multiplier
                )
            except Exception as e:
                logger.error(f"Redis rate limit check failed: {e}")
                # Fall back to local rate limiting
        
        return self.check_rate_limit_local(
            client_id, strategy, tier_multiplier
        )

# Global rate limiter instance
rate_limiter = RateLimiter()

class RateLimitMiddleware(BaseHTTPMiddleware):
    """Rate limiting middleware for FastAPI"""
    
    def __init__(self, app, rate_limiter: RateLimiter):
        super().__init__(app)
        self.rate_limiter = rate_limiter
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip rate limiting for health checks and metrics
        if request.url.path.startswith('/health') or request.url.path.startswith('/metrics'):
            return await call_next(request)
        
        # Check rate limit
        allowed, info = await self.rate_limiter.check_rate_limit(request)
        
        if not allowed:
            # Rate limit exceeded
            retry_after = info.get('retry_after', 60)
            
            logger.warning(
                f"Rate limit exceeded for {self.rate_limiter.get_client_id(request)} "
                f"on {request.url.path}"
            )
            
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": "Rate limit exceeded",
                    "message": "Too many requests. Please try again later.",
                    "retry_after_seconds": retry_after,
                    "details": info
                },
                headers={
                    "Retry-After": str(int(retry_after)),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(time.time() + retry_after))
                }
            )
        
        # Request allowed - process it
        response = await call_next(request)
        
        # Add rate limit headers
        response.headers["X-RateLimit-Remaining"] = str(info.get('requests_remaining', 0))
        if 'reset_time' in info:
            response.headers["X-RateLimit-Reset"] = str(int(info['reset_time']))
        
        return response

# Export utilities
__all__ = [
    'RateLimiter',
    'RateLimitMiddleware',
    'rate_limiter',
    'TokenBucketStrategy',
    'SlidingWindowStrategy',
    'LeakyBucketStrategy'
]