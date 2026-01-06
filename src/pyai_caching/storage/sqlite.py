"""SQLite storage backend for pyai-caching."""

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional


class SQLiteStorage:
    """SQLite storage backend for local caching without Redis.

    This backend uses Python's built-in sqlite3 module, requiring no external
    dependencies. It's ideal for local development and testing.

    Features:
        - No external dependencies (SQLite is built into Python)
        - Single file storage, easy to backup/share
        - Automatic TTL expiration
        - WAL mode for concurrent reads
        - Auto-creates directory and schema on first use

    Args:
        db_path: Path to the SQLite database file. Defaults to ".cache/pyai_cache.db".

    Example:
        storage = SQLiteStorage(db_path=".cache/llm_cache.db")
        storage.set("key", b"value", ttl_seconds=3600)
        data = storage.get("key")
        storage.close()
    """

    DEFAULT_DB_PATH = ".cache/pyai_cache.db"

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self._conn: Optional[sqlite3.Connection] = None
        self._initialized = False

    def _get_connection(self) -> sqlite3.Connection:
        """Get or create SQLite connection and initialize schema."""
        if self._conn is None:
            # Create parent directories if needed
            self.db_path.parent.mkdir(parents=True, exist_ok=True)

            # Connect with check_same_thread=False for potential multi-threaded access
            self._conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
            )

            # Enable WAL mode for better concurrent read performance
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")

            # Create schema if not exists
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS cache (
                    key TEXT PRIMARY KEY,
                    value BLOB NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    expires_at TIMESTAMP NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_expires ON cache(expires_at);
            """
            )
            self._conn.commit()
            self._initialized = True

        return self._conn

    def get(self, key: str) -> bytes | None:
        """Retrieve cached value by key.

        Returns None if the key doesn't exist or has expired.

        Args:
            key: The cache key to look up.

        Returns:
            The cached bytes value, or None if not found or expired.
        """
        conn = self._get_connection()
        cursor = conn.execute(
            """
            SELECT value FROM cache
            WHERE key = ? AND expires_at > datetime('now')
            """,
            (key,),
        )
        row = cursor.fetchone()
        return row[0] if row else None

    def set(self, key: str, value: bytes, ttl_seconds: int) -> None:
        """Store value with TTL.

        Args:
            key: The cache key.
            value: The bytes value to store.
            ttl_seconds: Time-to-live in seconds.
        """
        conn = self._get_connection()
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)

        # Format datetime as SQLite-compatible format (YYYY-MM-DD HH:MM:SS)
        conn.execute(
            """
            INSERT OR REPLACE INTO cache (key, value, expires_at)
            VALUES (?, ?, ?)
            """,
            (key, value, expires_at.strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()

    def delete(self, key: str) -> bool:
        """Delete a cached value.

        Args:
            key: The cache key to delete.

        Returns:
            True if the key was deleted, False if it didn't exist.
        """
        conn = self._get_connection()
        cursor = conn.execute("DELETE FROM cache WHERE key = ?", (key,))
        conn.commit()
        return cursor.rowcount > 0

    def cleanup_expired(self) -> int:
        """Remove expired entries from the cache.

        Call this periodically to reclaim space.

        Returns:
            Number of entries removed.
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "DELETE FROM cache WHERE expires_at <= datetime('now')"
        )
        conn.commit()
        return cursor.rowcount

    def get_stats(self) -> dict:
        """Get cache statistics for monitoring.

        Returns:
            Dictionary with:
                - entries: Number of non-expired cache entries
                - size_bytes: Total size of cached values in bytes
                - db_size_bytes: Size of the database file on disk
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(LENGTH(value)), 0) FROM cache "
            "WHERE expires_at > datetime('now')"
        )
        row = cursor.fetchone()

        return {
            "entries": row[0] or 0,
            "size_bytes": row[1] or 0,
            "db_size_bytes": self.db_path.stat().st_size
            if self.db_path.exists()
            else 0,
        }

    def close(self) -> None:
        """Close the SQLite connection."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None
            self._initialized = False

    def __enter__(self) -> "SQLiteStorage":
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        self.close()
