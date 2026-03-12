from typing import Optional, Any
import json
import hashlib
from datetime import timedelta

try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False


class CacheService:
    """Caching service with Redis backend or in-memory fallback"""
    
    def __init__(self, redis_url: Optional[str] = None):
        self._memory_cache = {}  # Fallback in-memory cache
        self.redis_client = None
        
        if REDIS_AVAILABLE and redis_url:
            try:
                self.redis_client = redis.from_url(redis_url, decode_responses=True)
                self.redis_client.ping()
            except Exception:
                pass  # Fall back to memory cache

    def _generate_key(self, prefix: str, *args, **kwargs) -> str:
        """Generate cache key from prefix and arguments"""
        key_data = f"{prefix}:{str(args)}:{str(sorted(kwargs.items()))}"
        return f"dpq:{hashlib.md5(key_data.encode()).hexdigest()}"

    def get(self, key: str) -> Optional[Any]:
        """Get value from cache"""
        if self.redis_client:
            try:
                value = self.redis_client.get(key)
                return json.loads(value) if value else None
            except Exception:
                pass
        
        return self._memory_cache.get(key)

    def set(self, key: str, value: Any, ttl: int = 300) -> bool:
        """Set value in cache with TTL in seconds"""
        if self.redis_client:
            try:
                serialized = json.dumps(value, default=str)
                self.redis_client.setex(key, ttl, serialized)
                return True
            except Exception:
                pass
        
        # Fallback to memory cache
        self._memory_cache[key] = value
        return True

    def delete(self, key: str) -> bool:
        """Delete key from cache"""
        if self.redis_client:
            try:
                self.redis_client.delete(key)
                return True
            except Exception:
                pass
        
        self._memory_cache.pop(key, None)
        return True

    def clear(self, pattern: str = "dpq:*") -> bool:
        """Clear cache keys matching pattern"""
        if self.redis_client:
            try:
                keys = self.redis_client.keys(pattern)
                if keys:
                    self.redis_client.delete(*keys)
                return True
            except Exception:
                pass
        
        self._memory_cache.clear()
        return True

    def get_stats(self) -> dict:
        """Get cache statistics"""
        if self.redis_client:
            try:
                info = self.redis_client.info()
                return {
                    "backend": "redis",
                    "used_memory": info.get("used_memory_human", "unknown"),
                    "connected_clients": info.get("connected_clients", 0),
                    "keys": self.redis_client.dbsize()
                }
            except Exception:
                pass
        
        return {
            "backend": "memory",
            "keys": len(self._memory_cache)
        }


# Global cache instance
_cache_instance: Optional[CacheService] = None


def get_cache() -> CacheService:
    """Get or create cache service instance"""
    global _cache_instance
    if _cache_instance is None:
        # Try to get Redis URL from environment
        import os
        redis_url = os.getenv("REDIS_URL")
        _cache_instance = CacheService(redis_url)
    return _cache_instance
