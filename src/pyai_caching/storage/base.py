"""Base protocol for cache storage backends."""

from typing import Protocol


class CacheStorageBackend(Protocol):
    """Protocol for cache storage backends.

    Storage backends must implement get(), set(), and close() methods.
    All methods are synchronous to match the current Redis usage pattern
    in cached_agent_run().
    """

    def get(self, key: str) -> bytes | None:
        """Retrieve cached value by key.

        Args:
            key: The cache key to look up.

        Returns:
            The cached bytes value, or None if not found or expired.
        """
        ...

    def set(self, key: str, value: bytes, ttl_seconds: int) -> None:
        """Store value with TTL.

        Args:
            key: The cache key.
            value: The bytes value to store.
            ttl_seconds: Time-to-live in seconds.
        """
        ...

    def close(self) -> None:
        """Close any resources held by the storage backend."""
        ...
