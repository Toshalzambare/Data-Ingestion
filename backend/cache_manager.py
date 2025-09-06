"""
Redis Caching Layer for Performance Optimization
Provides caching mechanisms for frequently accessed data
"""

import json
import pickle
import hashlib
from typing import Any, Optional, Union, Callable, Dict, List
from datetime import datetime, timedelta
import redis.asyncio as redis
import os
import asyncio
from functools import wraps
import logging

logger = logging.getLogger(__name__)

class CacheManager:
    """Manages Redis caching with various strategies"""
    
    def __init__(self):
        self.redis_client = None
        self.local_cache = {}  # Fallback local cache
        self.cache_stats = {
            'hits': 0,
            'misses': 0,
            'errors': 0
        }
        
        # Default TTL values (in seconds)
        self.default_ttl = {
            'user_data': 300,  # 5 minutes
            'search_results': 600,  # 10 minutes
            'file_metadata': 3600,  # 1 hour
            'api_responses': 120,  # 2 minutes
            'session_data': 1800,  # 30 minutes
            'computed_results': 900,  # 15 minutes
        }
    
    async def initialize(self):
        """Initialize Redis connection"""
        try:
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
            self.redis_client = await redis.from_url(
                redis_url,
                encoding="utf-8",
                decode_responses=False  # We'll handle encoding/decoding
            )
            await self.redis_client.ping()
            logger.info("Cache manager initialized with Redis")
        except Exception as e:
            logger.warning(f"Redis not available for caching: {e}")
            logger.info("Using local memory cache (limited functionality)")
    
    async def close(self):
        """Close Redis connection"""
        if self.redis_client:
            await self.redis_client.close()
    
    def _generate_cache_key(self, prefix: str, *args, **kwargs) -> str:
        """Generate a cache key from arguments"""
        # Create a unique key from args and kwargs
        key_parts = [prefix]
        
        for arg in args:
            if isinstance(arg, (str, int, float, bool)):
                key_parts.append(str(arg))
            else:
                # Hash complex objects
                key_parts.append(hashlib.md5(
                    json.dumps(arg, sort_keys=True, default=str).encode()
                ).hexdigest()[:8])
        
        for k, v in sorted(kwargs.items()):
            if isinstance(v, (str, int, float, bool)):
                key_parts.append(f"{k}:{v}")
            else:
                key_parts.append(f"{k}:{hashlib.md5(
                    json.dumps(v, sort_keys=True, default=str).encode()
                ).hexdigest()[:8]}")
        
        return ":".join(key_parts)
    
    def _serialize(self, value: Any) -> bytes:
        """Serialize value for storage"""
        try:
            # Try JSON first (for simple types)
            return json.dumps(value, default=str).encode()
        except (TypeError, ValueError):
            # Fall back to pickle for complex objects
            return pickle.dumps(value)
    
    def _deserialize(self, data: bytes) -> Any:
        """Deserialize value from storage"""
        if not data:
            return None
        
        try:
            # Try JSON first
            return json.loads(data.decode())
        except (json.JSONDecodeError, UnicodeDecodeError):
            # Fall back to pickle
            try:
                return pickle.loads(data)
            except Exception as e:
                logger.error(f"Failed to deserialize cache data: {e}")
                return None
    
    async def get(self, key: str) -> Optional[Any]:
        """Get value from cache"""
        try:
            if self.redis_client:
                data = await self.redis_client.get(key)
                if data:
                    self.cache_stats['hits'] += 1
                    return self._deserialize(data)
                else:
                    self.cache_stats['misses'] += 1
                    return None
            else:
                # Use local cache
                if key in self.local_cache:
                    entry = self.local_cache[key]
                    if entry['expires'] > datetime.utcnow():
                        self.cache_stats['hits'] += 1
                        return entry['value']
                    else:
                        del self.local_cache[key]
                
                self.cache_stats['misses'] += 1
                return None
                
        except Exception as e:
            logger.error(f"Cache get error for key {key}: {e}")
            self.cache_stats['errors'] += 1
            return None
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        category: Optional[str] = None
    ) -> bool:
        """Set value in cache with optional TTL"""
        try:
            # Determine TTL
            if ttl is None and category:
                ttl = self.default_ttl.get(category, 300)
            elif ttl is None:
                ttl = 300  # Default 5 minutes
            
            serialized = self._serialize(value)
            
            if self.redis_client:
                await self.redis_client.setex(key, ttl, serialized)
                return True
            else:
                # Use local cache
                self.local_cache[key] = {
                    'value': value,
                    'expires': datetime.utcnow() + timedelta(seconds=ttl)
                }
                # Limit local cache size
                if len(self.local_cache) > 1000:
                    # Remove expired entries
                    now = datetime.utcnow()
                    self.local_cache = {
                        k: v for k, v in self.local_cache.items()
                        if v['expires'] > now
                    }
                return True
                
        except Exception as e:
            logger.error(f"Cache set error for key {key}: {e}")
            self.cache_stats['errors'] += 1
            return False
    
    async def delete(self, key: str) -> bool:
        """Delete value from cache"""
        try:
            if self.redis_client:
                await self.redis_client.delete(key)
            else:
                if key in self.local_cache:
                    del self.local_cache[key]
            return True
        except Exception as e:
            logger.error(f"Cache delete error for key {key}: {e}")
            return False
    
    async def delete_pattern(self, pattern: str) -> int:
        """Delete all keys matching pattern"""
        count = 0
        try:
            if self.redis_client:
                keys = await self.redis_client.keys(pattern)
                if keys:
                    count = await self.redis_client.delete(*keys)
            else:
                # Local cache pattern matching
                keys_to_delete = [
                    k for k in self.local_cache.keys()
                    if self._match_pattern(k, pattern)
                ]
                for key in keys_to_delete:
                    del self.local_cache[key]
                count = len(keys_to_delete)
        except Exception as e:
            logger.error(f"Cache delete pattern error for {pattern}: {e}")
        
        return count
    
    def _match_pattern(self, key: str, pattern: str) -> bool:
        """Simple pattern matching for local cache"""
        # Convert Redis pattern to simple Python pattern
        import re
        pattern = pattern.replace('*', '.*').replace('?', '.')
        return bool(re.match(pattern, key))
    
    async def invalidate_user_cache(self, user_id: str):
        """Invalidate all cache entries for a specific user"""
        patterns = [
            f"user:{user_id}:*",
            f"session:{user_id}:*",
            f"search:{user_id}:*"
        ]
        
        total_deleted = 0
        for pattern in patterns:
            deleted = await self.delete_pattern(pattern)
            total_deleted += deleted
        
        logger.info(f"Invalidated {total_deleted} cache entries for user {user_id}")
        return total_deleted
    
    async def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        stats = self.cache_stats.copy()
        
        # Calculate hit rate
        total_requests = stats['hits'] + stats['misses']
        if total_requests > 0:
            stats['hit_rate'] = (stats['hits'] / total_requests) * 100
        else:
            stats['hit_rate'] = 0
        
        # Get Redis info if available
        if self.redis_client:
            try:
                info = await self.redis_client.info()
                stats['redis_memory_used'] = info.get('used_memory_human', 'N/A')
                stats['redis_connected_clients'] = info.get('connected_clients', 0)
                stats['redis_total_commands'] = info.get('total_commands_processed', 0)
            except Exception as e:
                logger.error(f"Failed to get Redis info: {e}")
        else:
            stats['cache_type'] = 'local_memory'
            stats['local_cache_size'] = len(self.local_cache)
        
        return stats

# Global cache manager instance
cache_manager = CacheManager()

def cached(
    ttl: Optional[int] = None,
    category: Optional[str] = None,
    key_prefix: Optional[str] = None
):
    """Decorator for caching function results"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # Generate cache key
            prefix = key_prefix or f"func:{func.__module__}.{func.__name__}"
            cache_key = cache_manager._generate_cache_key(prefix, *args, **kwargs)
            
            # Try to get from cache
            cached_result = await cache_manager.get(cache_key)
            if cached_result is not None:
                logger.debug(f"Cache hit for {func.__name__}")
                return cached_result
            
            # Execute function
            result = await func(*args, **kwargs)
            
            # Store in cache
            await cache_manager.set(cache_key, result, ttl, category)
            logger.debug(f"Cached result for {func.__name__}")
            
            return result
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            # For sync functions, we can't use async cache
            # Just execute the function
            return func(*args, **kwargs)
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator

def invalidate_cache(patterns: Union[str, List[str]]):
    """Decorator to invalidate cache after function execution"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # Execute function
            result = await func(*args, **kwargs)
            
            # Invalidate cache
            pattern_list = patterns if isinstance(patterns, list) else [patterns]
            for pattern in pattern_list:
                await cache_manager.delete_pattern(pattern)
            
            return result
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            # For sync functions, just execute
            return func(*args, **kwargs)
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator

class CachedResult:
    """Context manager for manual cache management"""
    
    def __init__(self, key: str, ttl: Optional[int] = None, category: Optional[str] = None):
        self.key = key
        self.ttl = ttl
        self.category = category
        self.value = None
    
    async def __aenter__(self):
        """Try to get cached value"""
        self.value = await cache_manager.get(self.key)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Store value if not cached and no exception"""
        if exc_type is None and self.value is None and hasattr(self, 'result'):
            await cache_manager.set(self.key, self.result, self.ttl, self.category)
    
    def set_result(self, value: Any):
        """Set the result to be cached"""
        self.result = value
        return value

# Specific cache functions for common use cases
async def cache_user_data(user_id: str, data: Dict[str, Any]) -> bool:
    """Cache user-specific data"""
    key = f"user:{user_id}:data"
    return await cache_manager.set(key, data, category='user_data')

async def get_cached_user_data(user_id: str) -> Optional[Dict[str, Any]]:
    """Get cached user data"""
    key = f"user:{user_id}:data"
    return await cache_manager.get(key)

async def cache_search_results(
    query: str,
    user_id: str,
    results: List[Dict[str, Any]]
) -> bool:
    """Cache search results"""
    key = cache_manager._generate_cache_key(
        f"search:{user_id}",
        query=query
    )
    return await cache_manager.set(key, results, category='search_results')

async def get_cached_search_results(
    query: str,
    user_id: str
) -> Optional[List[Dict[str, Any]]]:
    """Get cached search results"""
    key = cache_manager._generate_cache_key(
        f"search:{user_id}",
        query=query
    )
    return await cache_manager.get(key)

# Export utilities
__all__ = [
    'CacheManager',
    'cache_manager',
    'cached',
    'invalidate_cache',
    'CachedResult',
    'cache_user_data',
    'get_cached_user_data',
    'cache_search_results',
    'get_cached_search_results'
]