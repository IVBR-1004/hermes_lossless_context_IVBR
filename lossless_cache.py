"""
Lossless Context Cache - Performance optimization through caching.

Provides caching mechanisms for the lossless context system to improve
performance and reduce database queries.
"""

import time
import hashlib
import json
from typing import Any, Dict, Optional, List
from dataclasses import dataclass, field
from collections import OrderedDict
import threading

@dataclass
class CacheEntry:
    """Cache entry with metadata."""
    key: str
    value: Any
    created_at: float
    accessed_at: float
    access_count: int = 0
    size: int = 0
    
    def touch(self):
        """Update access timestamp."""
        self.accessed_at = time.time()
        self.access_count += 1

class LosslessContextCache:
    """LRU cache for lossless context system."""
    
    def __init__(self, max_size: int = 1000, ttl: int = 300):
        """Initialize cache.
        
        Args:
            max_size: Maximum number of entries
            ttl: Time-to-live in seconds (default: 5 minutes)
        """
        self.max_size = max_size
        self.ttl = ttl
        self._cache = OrderedDict()
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0
    
    def _make_key(self, *args, **kwargs) -> str:
        """Create cache key from arguments."""
        key_data = {
            'args': args,
            'kwargs': sorted(kwargs.items())
        }
        key_str = json.dumps(key_data, sort_keys=True, default=str)
        return hashlib.sha256(key_str.encode()).hexdigest()[:16]
    
    def get(self, key: str) -> Optional[Any]:
        """Get value from cache.
        
        Args:
            key: Cache key
            
        Returns:
            Cached value or None if not found/expired
        """
        with self._lock:
            if key not in self._cache:
                self._misses += 1
                return None
            
            entry = self._cache[key]
            
            # Check if expired
            if time.time() - entry.created_at > self.ttl:
                del self._cache[key]
                self._misses += 1
                return None
            
            # Move to end (most recently used)
            self._cache.move_to_end(key)
            entry.touch()
            self._hits += 1
            
            return entry.value
    
    def set(self, key: str, value: Any, size: int = 0):
        """Set value in cache.
        
        Args:
            key: Cache key
            value: Value to cache
            size: Size of value (optional)
        """
        with self._lock:
            # Remove oldest if at capacity
            while len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)
            
            now = time.time()
            self._cache[key] = CacheEntry(
                key=key,
                value=value,
                created_at=now,
                accessed_at=now,
                access_count=1,
                size=size
            )
    
    def delete(self, key: str):
        """Delete value from cache.
        
        Args:
            key: Cache key
        """
        with self._lock:
            if key in self._cache:
                del self._cache[key]
    
    def clear(self):
        """Clear all cache entries."""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics.
        
        Returns:
            Cache statistics
        """
        with self._lock:
            total = self._hits + self._misses
            hit_rate = self._hits / total if total > 0 else 0
            
            return {
                'size': len(self._cache),
                'max_size': self.max_size,
                'hits': self._hits,
                'misses': self._misses,
                'hit_rate': hit_rate,
                'ttl': self.ttl
            }
    
    def cleanup_expired(self) -> int:
        """Remove expired entries.
        
        Returns:
            Number of entries removed
        """
        with self._lock:
            now = time.time()
            expired_keys = [
                key for key, entry in self._cache.items()
                if now - entry.created_at > self.ttl
            ]
            
            for key in expired_keys:
                del self._cache[key]
            
            return len(expired_keys)

# Global cache instances
_context_cache = LosslessContextCache(max_size=1000, ttl=300)
_search_cache = LosslessContextCache(max_size=500, ttl=60)
_summary_cache = LosslessContextCache(max_size=200, ttl=600)

def get_context_cache() -> LosslessContextCache:
    """Get global context cache."""
    return _context_cache

def get_search_cache() -> LosslessContextCache:
    """Get global search cache."""
    return _search_cache

def get_summary_cache() -> LosslessContextCache:
    """Get global summary cache."""
    return _summary_cache

def cached_context(max_tokens: int = 50000):
    """Decorator for caching context retrieval.
    
    Usage:
        @cached_context(max_tokens=50000)
        def get_context(session_id, max_tokens=50000):
            ...
    
    Args:
        max_tokens: Maximum tokens to include
        
    Returns:
        Decorated function
    """
    def decorator(func):
        def wrapper(session_id, *args, **kwargs):
            cache = get_context_cache()
            cache_key = cache._make_key(session_id, max_tokens)
            
            # Try to get from cache
            cached_result = cache.get(cache_key)
            if cached_result is not None:
                return cached_result
            
            # Call function and cache result
            result = func(session_id, *args, **kwargs)
            cache.set(cache_key, result)
            
            return result
        return wrapper
    return decorator

def cached_search(query: str, limit: int = 20):
    """Decorator for caching search results.
    
    Usage:
        @cached_search(query="...", limit=20)
        def search(session_id, query, limit=20):
            ...
    
    Args:
        query: Search query
        limit: Maximum results
        
    Returns:
        Decorated function
    """
    def decorator(func):
        def wrapper(session_id, *args, **kwargs):
            cache = get_search_cache()
            cache_key = cache._make_key(session_id, query, limit)
            
            # Try to get from cache
            cached_result = cache.get(cache_key)
            if cached_result is not None:
                return cached_result
            
            # Call function and cache result
            result = func(session_id, *args, **kwargs)
            cache.set(cache_key, result)
            
            return result
        return wrapper
    return decorator

def cached_summary(summary_id: str):
    """Decorator for caching summary retrieval.
    
    Usage:
        @cached_summary(summary_id="...")
        def get_summary(summary_id):
            ...
    
    Args:
        summary_id: Summary ID
        
    Returns:
        Decorated function
    """
    def decorator(func):
        def wrapper(summary_id, *args, **kwargs):
            cache = get_summary_cache()
            cache_key = cache._make_key(summary_id)
            
            # Try to get from cache
            cached_result = cache.get(cache_key)
            if cached_result is not None:
                return cached_result
            
            # Call function and cache result
            result = func(summary_id, *args, **kwargs)
            cache.set(cache_key, result)
            
            return result
        return wrapper
    return decorator

def clear_all_caches():
    """Clear all caches."""
    get_context_cache().clear()
    get_search_cache().clear()
    get_summary_cache().clear()

def get_all_cache_stats() -> Dict[str, Any]:
    """Get statistics for all caches.
    
    Returns:
        Cache statistics for all caches
    """
    return {
        'context_cache': get_context_cache().get_stats(),
        'search_cache': get_search_cache().get_stats(),
        'summary_cache': get_summary_cache().get_stats()
    }

def cleanup_all_caches() -> Dict[str, int]:
    """Cleanup expired entries in all caches.
    
    Returns:
        Number of entries removed per cache
    """
    return {
        'context_cache': get_context_cache().cleanup_expired(),
        'search_cache': get_search_cache().cleanup_expired(),
        'summary_cache': get_summary_cache().cleanup_expired()
    }
