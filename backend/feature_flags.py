"""
Feature Flags System for Gradual Rollout and A/B Testing
Provides dynamic feature control without code deployment
"""

import json
import os
import random
import hashlib
from typing import Dict, Any, Optional, List, Union
from datetime import datetime, timedelta
from enum import Enum
import redis.asyncio as redis
from fastapi import Request
import logging

logger = logging.getLogger(__name__)

class FeatureFlagType(Enum):
    """Types of feature flags"""
    BOOLEAN = "boolean"  # Simple on/off
    PERCENTAGE = "percentage"  # Percentage-based rollout
    USER_LIST = "user_list"  # Specific users only
    USER_ATTRIBUTE = "user_attribute"  # Based on user attributes
    TIME_BASED = "time_based"  # Active during specific time periods
    AB_TEST = "ab_test"  # A/B testing with variants

class FeatureFlag:
    """Represents a single feature flag"""
    
    def __init__(
        self,
        name: str,
        flag_type: FeatureFlagType,
        enabled: bool = False,
        config: Optional[Dict[str, Any]] = None,
        description: str = "",
        tags: Optional[List[str]] = None
    ):
        self.name = name
        self.flag_type = flag_type
        self.enabled = enabled
        self.config = config or {}
        self.description = description
        self.tags = tags or []
        self.created_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "name": self.name,
            "flag_type": self.flag_type.value,
            "enabled": self.enabled,
            "config": self.config,
            "description": self.description,
            "tags": self.tags,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'FeatureFlag':
        """Create from dictionary"""
        flag = cls(
            name=data["name"],
            flag_type=FeatureFlagType(data["flag_type"]),
            enabled=data.get("enabled", False),
            config=data.get("config", {}),
            description=data.get("description", ""),
            tags=data.get("tags", [])
        )
        if "created_at" in data:
            flag.created_at = datetime.fromisoformat(data["created_at"])
        if "updated_at" in data:
            flag.updated_at = datetime.fromisoformat(data["updated_at"])
        return flag

class FeatureFlagManager:
    """Manages feature flags with Redis backend"""
    
    def __init__(self):
        self.redis_client = None
        self.cache_ttl = 300  # 5 minutes cache
        self.local_cache = {}
        self.last_cache_update = {}
        
        # Define default feature flags
        self.default_flags = {
            # New features
            "new_chat_ui": FeatureFlag(
                name="new_chat_ui",
                flag_type=FeatureFlagType.PERCENTAGE,
                enabled=True,
                config={"percentage": 50},
                description="New chat interface with improved UX"
            ),
            "advanced_search": FeatureFlag(
                name="advanced_search",
                flag_type=FeatureFlagType.USER_ATTRIBUTE,
                enabled=True,
                config={"required_tier": ["premium", "enterprise"]},
                description="Advanced search with AI-powered filters"
            ),
            "bulk_export": FeatureFlag(
                name="bulk_export",
                flag_type=FeatureFlagType.BOOLEAN,
                enabled=False,
                description="Bulk export functionality"
            ),
            "real_time_collaboration": FeatureFlag(
                name="real_time_collaboration",
                flag_type=FeatureFlagType.AB_TEST,
                enabled=True,
                config={
                    "variants": {
                        "control": 50,
                        "websocket": 25,
                        "sse": 25
                    }
                },
                description="Real-time collaboration features"
            ),
            "maintenance_mode": FeatureFlag(
                name="maintenance_mode",
                flag_type=FeatureFlagType.BOOLEAN,
                enabled=False,
                description="System maintenance mode"
            ),
            "rate_limiting_strict": FeatureFlag(
                name="rate_limiting_strict",
                flag_type=FeatureFlagType.TIME_BASED,
                enabled=True,
                config={
                    "start_hour": 8,
                    "end_hour": 20,
                    "timezone": "UTC"
                },
                description="Strict rate limiting during peak hours"
            )
        }
    
    async def initialize(self):
        """Initialize Redis connection and load flags"""
        try:
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
            self.redis_client = await redis.from_url(redis_url)
            await self.redis_client.ping()
            
            # Load default flags to Redis if not present
            for flag_name, flag in self.default_flags.items():
                key = f"feature_flag:{flag_name}"
                if not await self.redis_client.exists(key):
                    await self.redis_client.set(
                        key,
                        json.dumps(flag.to_dict()),
                        ex=86400  # 24 hours
                    )
            
            logger.info("Feature flag manager initialized with Redis")
        except Exception as e:
            logger.warning(f"Redis not available for feature flags: {e}")
            logger.info("Using local memory for feature flags")
    
    async def close(self):
        """Close Redis connection"""
        if self.redis_client:
            await self.redis_client.close()
    
    def _get_user_hash(self, user_id: str, flag_name: str) -> int:
        """Generate consistent hash for user/flag combination"""
        hash_input = f"{user_id}:{flag_name}"
        return int(hashlib.md5(hash_input.encode()).hexdigest(), 16)
    
    async def get_flag(self, flag_name: str) -> Optional[FeatureFlag]:
        """Get a feature flag by name"""
        # Check local cache first
        cache_key = flag_name
        if cache_key in self.local_cache:
            last_update = self.last_cache_update.get(cache_key, 0)
            if datetime.utcnow().timestamp() - last_update < self.cache_ttl:
                return self.local_cache[cache_key]
        
        # Try Redis
        if self.redis_client:
            try:
                key = f"feature_flag:{flag_name}"
                data = await self.redis_client.get(key)
                if data:
                    flag = FeatureFlag.from_dict(json.loads(data))
                    # Update local cache
                    self.local_cache[cache_key] = flag
                    self.last_cache_update[cache_key] = datetime.utcnow().timestamp()
                    return flag
            except Exception as e:
                logger.error(f"Error fetching flag from Redis: {e}")
        
        # Fall back to default flags
        return self.default_flags.get(flag_name)
    
    async def set_flag(self, flag: FeatureFlag) -> bool:
        """Update a feature flag"""
        flag.updated_at = datetime.utcnow()
        
        # Update in Redis
        if self.redis_client:
            try:
                key = f"feature_flag:{flag.name}"
                await self.redis_client.set(
                    key,
                    json.dumps(flag.to_dict()),
                    ex=86400  # 24 hours
                )
                # Invalidate local cache
                if flag.name in self.local_cache:
                    del self.local_cache[flag.name]
                return True
            except Exception as e:
                logger.error(f"Error setting flag in Redis: {e}")
        
        # Update local memory
        self.default_flags[flag.name] = flag
        return True
    
    async def is_enabled(
        self,
        flag_name: str,
        user_id: Optional[str] = None,
        user_attributes: Optional[Dict[str, Any]] = None,
        request: Optional[Request] = None
    ) -> Union[bool, str]:
        """Check if a feature flag is enabled for a user"""
        flag = await self.get_flag(flag_name)
        
        if not flag or not flag.enabled:
            return False
        
        # Check based on flag type
        if flag.flag_type == FeatureFlagType.BOOLEAN:
            return True
        
        elif flag.flag_type == FeatureFlagType.PERCENTAGE:
            if not user_id:
                return random.random() * 100 < flag.config.get("percentage", 0)
            
            # Use consistent hashing for user
            user_hash = self._get_user_hash(user_id, flag_name)
            return (user_hash % 100) < flag.config.get("percentage", 0)
        
        elif flag.flag_type == FeatureFlagType.USER_LIST:
            if not user_id:
                return False
            allowed_users = flag.config.get("users", [])
            return user_id in allowed_users
        
        elif flag.flag_type == FeatureFlagType.USER_ATTRIBUTE:
            if not user_attributes:
                return False
            
            for attr_name, required_values in flag.config.items():
                if attr_name in user_attributes:
                    user_value = user_attributes[attr_name]
                    if isinstance(required_values, list):
                        if user_value not in required_values:
                            return False
                    elif user_value != required_values:
                        return False
                else:
                    return False
            return True
        
        elif flag.flag_type == FeatureFlagType.TIME_BASED:
            current_time = datetime.utcnow()
            start_hour = flag.config.get("start_hour", 0)
            end_hour = flag.config.get("end_hour", 24)
            
            current_hour = current_time.hour
            if start_hour <= end_hour:
                return start_hour <= current_hour < end_hour
            else:  # Wraps around midnight
                return current_hour >= start_hour or current_hour < end_hour
        
        elif flag.flag_type == FeatureFlagType.AB_TEST:
            if not user_id:
                # Random assignment for anonymous users
                variants = flag.config.get("variants", {})
                rand = random.random() * 100
                cumulative = 0
                for variant, percentage in variants.items():
                    cumulative += percentage
                    if rand < cumulative:
                        return variant
                return "control"
            
            # Consistent assignment for identified users
            variants = flag.config.get("variants", {})
            user_hash = self._get_user_hash(user_id, flag_name)
            bucket = user_hash % 100
            
            cumulative = 0
            for variant, percentage in variants.items():
                cumulative += percentage
                if bucket < cumulative:
                    return variant
            return "control"
        
        return False
    
    async def get_all_flags(self) -> Dict[str, FeatureFlag]:
        """Get all feature flags"""
        all_flags = {}
        
        # Get from Redis if available
        if self.redis_client:
            try:
                keys = await self.redis_client.keys("feature_flag:*")
                for key in keys:
                    data = await self.redis_client.get(key)
                    if data:
                        flag = FeatureFlag.from_dict(json.loads(data))
                        all_flags[flag.name] = flag
            except Exception as e:
                logger.error(f"Error fetching all flags from Redis: {e}")
        
        # Merge with default flags
        for name, flag in self.default_flags.items():
            if name not in all_flags:
                all_flags[name] = flag
        
        return all_flags
    
    async def get_user_flags(
        self,
        user_id: str,
        user_attributes: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Union[bool, str]]:
        """Get all feature flags for a specific user"""
        all_flags = await self.get_all_flags()
        user_flags = {}
        
        for flag_name, flag in all_flags.items():
            user_flags[flag_name] = await self.is_enabled(
                flag_name,
                user_id,
                user_attributes
            )
        
        return user_flags
    
    async def log_flag_evaluation(
        self,
        flag_name: str,
        user_id: Optional[str],
        result: Union[bool, str],
        request: Optional[Request] = None
    ):
        """Log feature flag evaluation for analytics"""
        log_entry = {
            "flag_name": flag_name,
            "user_id": user_id,
            "result": result,
            "timestamp": datetime.utcnow().isoformat(),
            "ip": request.client.host if request and request.client else None,
            "user_agent": request.headers.get("User-Agent") if request else None
        }
        
        # Log to Redis for analytics
        if self.redis_client:
            try:
                key = f"flag_evaluation:{flag_name}:{datetime.utcnow().strftime('%Y%m%d')}"
                await self.redis_client.lpush(key, json.dumps(log_entry))
                await self.redis_client.expire(key, 86400 * 7)  # Keep for 7 days
            except Exception as e:
                logger.error(f"Error logging flag evaluation: {e}")
        
        # Also log to application logger
        logger.debug(f"Feature flag evaluation: {log_entry}")

# Global feature flag manager instance
feature_flags = FeatureFlagManager()

# Decorator for feature flag checking
def feature_flag_required(flag_name: str, default: bool = False):
    """Decorator to check feature flag before executing function"""
    def decorator(func):
        async def async_wrapper(*args, **kwargs):
            # Try to get user context from kwargs or request
            user_id = kwargs.get('user_id')
            request = kwargs.get('request')
            
            if request and hasattr(request.state, 'user_id'):
                user_id = request.state.user_id
            
            is_enabled = await feature_flags.is_enabled(flag_name, user_id)
            
            if not is_enabled and not default:
                raise HTTPException(
                    status_code=403,
                    detail=f"Feature '{flag_name}' is not enabled for this user"
                )
            
            # Pass the flag status to the function
            kwargs['_feature_flag_status'] = is_enabled
            return await func(*args, **kwargs)
        
        def sync_wrapper(*args, **kwargs):
            # For sync functions, use default flag value
            kwargs['_feature_flag_status'] = default
            return func(*args, **kwargs)
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    return decorator

# Export utilities
__all__ = [
    'FeatureFlagType',
    'FeatureFlag',
    'FeatureFlagManager',
    'feature_flags',
    'feature_flag_required'
]