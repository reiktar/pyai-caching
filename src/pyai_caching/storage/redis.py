"""Redis storage backend for pyai-caching."""

import os
from typing import Optional
from urllib.parse import urlparse

from ..config import ConfigurationError
from ..exceptions import CacheError


class RedisStorage:
    """Redis storage backend.

    This backend uses Redis for caching. It preserves backward compatibility
    with the original pyai-caching behavior using the LLM_CACHE_REDIS_URL
    environment variable.

    Args:
        redis_url: Redis connection URL. If not provided, uses the
            LLM_CACHE_REDIS_URL environment variable.

    Example:
        storage = RedisStorage(redis_url="redis://localhost:6379/0")
        storage.set("key", b"value", ttl_seconds=3600)
        data = storage.get("key")
    """

    def __init__(self, redis_url: Optional[str] = None):
        self._redis_url = redis_url
        self._client: Optional["redis.Redis"] = None

    def _get_redis_url(self) -> str:
        """Get Redis URL from parameter or environment."""
        if self._redis_url:
            return self._redis_url

        redis_url = os.getenv("LLM_CACHE_REDIS_URL")
        if not redis_url:
            raise ConfigurationError(
                "Redis URL not configured. Please set LLM_CACHE_REDIS_URL environment variable.\n"
                "Example formats:\n"
                "  - redis://localhost:6379/0\n"
                "  - redis://username:password@hostname:port/db_number\n"
                "  - redis+sentinel://localhost:26379/mymaster/0\n"
                "  - rediss://hostname:port/0  # SSL/TLS connection"
            )

        try:
            parsed = urlparse(redis_url)
            if parsed.scheme not in ("redis", "rediss", "redis+sentinel"):
                raise ValueError(f"Invalid Redis URL scheme: {parsed.scheme}")
            return redis_url
        except Exception as e:
            raise ConfigurationError(f"Invalid Redis URL format: {e}")

    def _get_client(self) -> "redis.Redis":
        """Get or create Redis client."""
        if self._client is None:
            try:
                import redis
            except ImportError:
                raise ImportError(
                    "redis package is required for RedisStorage. "
                    "Install it with: pip install pyai-caching[redis]"
                )

            redis_url = self._get_redis_url()
            self._client = redis.from_url(redis_url)
        return self._client

    def get(self, key: str) -> bytes | None:
        """Retrieve cached value by key.

        Args:
            key: The cache key to look up.

        Returns:
            The cached bytes value, or None if not found.

        Raises:
            CacheError: If there's an error communicating with Redis.
        """
        try:
            client = self._get_client()
            result = client.get(key)
            return bytes(result) if result else None
        except Exception as e:
            raise CacheError(f"Error getting key '{key}' from Redis: {e}")

    def set(self, key: str, value: bytes, ttl_seconds: int) -> None:
        """Store value with TTL.

        Args:
            key: The cache key.
            value: The bytes value to store.
            ttl_seconds: Time-to-live in seconds.

        Raises:
            CacheError: If there's an error communicating with Redis.
        """
        try:
            client = self._get_client()
            client.set(key, value, ex=ttl_seconds)
        except Exception as e:
            raise CacheError(f"Error setting key '{key}' in Redis: {e}")

    def close(self) -> None:
        """Close Redis connection."""
        if self._client is not None:
            self._client.close()
            self._client = None
