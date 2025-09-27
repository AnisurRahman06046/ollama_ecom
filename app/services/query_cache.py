"""Query caching service for production optimization."""

import hashlib
import json
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timedelta
from app.utils.logger import logger


class QueryCache:
    """In-memory cache for query results."""

    def __init__(self, default_ttl: int = 3600):
        """
        Initialize cache.

        Args:
            default_ttl: Default time-to-live in seconds (1 hour)
        """
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.default_ttl = default_ttl
        self.hit_count = 0
        self.miss_count = 0

    def _generate_cache_key(
        self,
        shop_id: int,
        question: str,
        date_sensitive: bool = False
    ) -> str:
        """
        Generate unique cache key.

        Args:
            shop_id: Shop identifier
            question: User question
            date_sensitive: Include date in key for time-sensitive queries

        Returns:
            MD5 hash key
        """
        # Normalize question
        normalized_question = question.lower().strip()

        # Build key components
        key_parts = [str(shop_id), normalized_question]

        # Add date for time-sensitive queries
        if date_sensitive or any(
            term in normalized_question
            for term in ["today", "yesterday", "this week", "this month", "last"]
        ):
            key_parts.append(datetime.now().strftime("%Y-%m-%d"))

        # Generate hash
        key_string = "_".join(key_parts)
        return hashlib.md5(key_string.encode()).hexdigest()

    def get(
        self,
        shop_id: int,
        question: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get cached result.

        Args:
            shop_id: Shop identifier
            question: User question

        Returns:
            Cached result or None if not found/expired
        """
        cache_key = self._generate_cache_key(shop_id, question)

        if cache_key in self.cache:
            entry = self.cache[cache_key]

            # Check expiration
            if entry["expires_at"] > datetime.now():
                self.hit_count += 1
                logger.debug(f"Cache hit for key: {cache_key[:8]}...")

                # Update access time
                entry["last_accessed"] = datetime.now()
                entry["access_count"] += 1

                return entry["data"]
            else:
                # Remove expired entry
                del self.cache[cache_key]
                logger.debug(f"Cache expired for key: {cache_key[:8]}...")

        self.miss_count += 1
        return None

    def set(
        self,
        shop_id: int,
        question: str,
        data: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> None:
        """
        Store result in cache.

        Args:
            shop_id: Shop identifier
            question: User question
            data: Result data to cache
            ttl: Time-to-live in seconds (uses default if not specified)
        """
        cache_key = self._generate_cache_key(shop_id, question)
        ttl = ttl or self.default_ttl

        self.cache[cache_key] = {
            "data": data,
            "created_at": datetime.now(),
            "expires_at": datetime.now() + timedelta(seconds=ttl),
            "last_accessed": datetime.now(),
            "access_count": 0,
            "shop_id": shop_id,
            "question": question
        }

        logger.debug(f"Cached result for key: {cache_key[:8]}... (TTL: {ttl}s)")

        # Cleanup old entries periodically
        if len(self.cache) > 100:
            self._cleanup_expired()

    def invalidate(self, shop_id: Optional[int] = None) -> int:
        """
        Invalidate cache entries.

        Args:
            shop_id: If specified, only invalidate entries for this shop

        Returns:
            Number of entries invalidated
        """
        if shop_id is None:
            # Clear all
            count = len(self.cache)
            self.cache.clear()
            logger.info(f"Cleared entire cache ({count} entries)")
            return count

        # Clear specific shop
        keys_to_remove = [
            key for key, entry in self.cache.items()
            if entry.get("shop_id") == shop_id
        ]

        for key in keys_to_remove:
            del self.cache[key]

        logger.info(f"Invalidated {len(keys_to_remove)} cache entries for shop {shop_id}")
        return len(keys_to_remove)

    def _cleanup_expired(self) -> None:
        """Remove expired entries."""
        now = datetime.now()
        expired_keys = [
            key for key, entry in self.cache.items()
            if entry["expires_at"] <= now
        ]

        for key in expired_keys:
            del self.cache[key]

        if expired_keys:
            logger.debug(f"Cleaned up {len(expired_keys)} expired cache entries")

    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.

        Returns:
            Cache performance metrics
        """
        total_requests = self.hit_count + self.miss_count
        hit_rate = (self.hit_count / total_requests * 100) if total_requests > 0 else 0

        # Calculate average TTL remaining
        now = datetime.now()
        ttl_remaining = []
        for entry in self.cache.values():
            remaining = (entry["expires_at"] - now).total_seconds()
            if remaining > 0:
                ttl_remaining.append(remaining)

        avg_ttl = sum(ttl_remaining) / len(ttl_remaining) if ttl_remaining else 0

        return {
            "entries": len(self.cache),
            "hits": self.hit_count,
            "misses": self.miss_count,
            "hit_rate": f"{hit_rate:.1f}%",
            "avg_ttl_remaining": f"{avg_ttl:.0f}s",
            "memory_estimate": f"{len(json.dumps(self.cache)) / 1024:.1f}KB"
        }

    def warmup(self, common_queries: List[Tuple[int, str, Dict[str, Any]]]) -> None:
        """
        Pre-populate cache with common queries.

        Args:
            common_queries: List of (shop_id, question, result) tuples
        """
        for shop_id, question, result in common_queries:
            self.set(shop_id, question, result, ttl=7200)  # 2 hours for warmup

        logger.info(f"Cache warmed up with {len(common_queries)} entries")


# Import types are already at the top of file

# Global cache instance
query_cache = QueryCache(default_ttl=3600)  # 1 hour default TTL