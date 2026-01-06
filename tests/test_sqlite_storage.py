"""Tests for SQLite storage backend."""

import os
import tempfile
import time
from pathlib import Path

import pytest

from pyai_caching.storage import SQLiteStorage


class TestSQLiteStorage:
    """Tests for SQLiteStorage class."""

    @pytest.fixture
    def temp_db_path(self):
        """Create a temporary database path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir) / "test_cache.db"

    @pytest.fixture
    def storage(self, temp_db_path):
        """Create a SQLiteStorage instance for testing."""
        storage = SQLiteStorage(db_path=temp_db_path)
        yield storage
        storage.close()

    def test_init_creates_directory(self, temp_db_path):
        """Test that initialization creates the parent directory."""
        nested_path = temp_db_path.parent / "nested" / "cache.db"
        storage = SQLiteStorage(db_path=nested_path)
        storage.get("test")  # Trigger initialization
        assert nested_path.parent.exists()
        storage.close()

    def test_set_and_get(self, storage):
        """Test basic set and get operations."""
        key = "test_key"
        value = b"test_value"
        ttl = 3600

        storage.set(key, value, ttl)
        result = storage.get(key)

        assert result == value

    def test_get_nonexistent_key(self, storage):
        """Test that getting a nonexistent key returns None."""
        result = storage.get("nonexistent_key")
        assert result is None

    def test_get_expired_key(self, storage):
        """Test that expired keys return None."""
        key = "expiring_key"
        value = b"expiring_value"
        ttl = 1  # 1 second TTL

        storage.set(key, value, ttl)

        # Wait for expiration
        time.sleep(1.5)

        result = storage.get(key)
        assert result is None

    def test_overwrite_existing_key(self, storage):
        """Test that setting the same key overwrites the value."""
        key = "overwrite_key"
        value1 = b"value1"
        value2 = b"value2"

        storage.set(key, value1, 3600)
        storage.set(key, value2, 3600)

        result = storage.get(key)
        assert result == value2

    def test_delete_existing_key(self, storage):
        """Test deleting an existing key."""
        key = "delete_key"
        value = b"delete_value"

        storage.set(key, value, 3600)
        deleted = storage.delete(key)

        assert deleted is True
        assert storage.get(key) is None

    def test_delete_nonexistent_key(self, storage):
        """Test deleting a nonexistent key."""
        deleted = storage.delete("nonexistent_key")
        assert deleted is False

    def test_cleanup_expired(self, storage):
        """Test cleanup of expired entries."""
        # Add some entries with short TTL
        storage.set("short1", b"value1", 1)
        storage.set("short2", b"value2", 1)
        storage.set("long", b"value3", 3600)

        # Wait for short ones to expire
        time.sleep(1.5)

        # Cleanup
        removed = storage.cleanup_expired()

        assert removed == 2
        assert storage.get("short1") is None
        assert storage.get("short2") is None
        assert storage.get("long") == b"value3"

    def test_get_stats(self, storage):
        """Test getting cache statistics."""
        storage.set("key1", b"value1", 3600)
        storage.set("key2", b"value2value2", 3600)

        stats = storage.get_stats()

        assert stats["entries"] == 2
        assert stats["size_bytes"] == len(b"value1") + len(b"value2value2")
        assert stats["db_size_bytes"] > 0

    def test_get_stats_empty(self, storage):
        """Test getting stats for empty cache."""
        stats = storage.get_stats()

        assert stats["entries"] == 0
        assert stats["size_bytes"] == 0

    def test_close_and_reopen(self, temp_db_path):
        """Test that data persists after close and reopen."""
        key = "persist_key"
        value = b"persist_value"

        # Create, set, close
        storage1 = SQLiteStorage(db_path=temp_db_path)
        storage1.set(key, value, 3600)
        storage1.close()

        # Reopen and verify
        storage2 = SQLiteStorage(db_path=temp_db_path)
        result = storage2.get(key)
        storage2.close()

        assert result == value

    def test_context_manager(self, temp_db_path):
        """Test using SQLiteStorage as a context manager."""
        key = "context_key"
        value = b"context_value"

        with SQLiteStorage(db_path=temp_db_path) as storage:
            storage.set(key, value, 3600)
            result = storage.get(key)

        assert result == value

    def test_binary_data(self, storage):
        """Test storing and retrieving binary data."""
        key = "binary_key"
        # Binary data with all byte values
        value = bytes(range(256))

        storage.set(key, value, 3600)
        result = storage.get(key)

        assert result == value

    def test_large_value(self, storage):
        """Test storing and retrieving large values."""
        key = "large_key"
        # 1MB of data
        value = b"x" * (1024 * 1024)

        storage.set(key, value, 3600)
        result = storage.get(key)

        assert result == value

    def test_special_characters_in_key(self, storage):
        """Test keys with special characters."""
        keys_and_values = [
            ("key with spaces", b"value1"),
            ("key|with|pipes", b"value2"),
            ("key\nwith\nnewlines", b"value3"),
            ("key'with'quotes", b"value4"),
            ('key"with"double', b"value5"),
        ]

        for key, value in keys_and_values:
            storage.set(key, value, 3600)
            result = storage.get(key)
            assert result == value, f"Failed for key: {key!r}"

    def test_default_db_path(self):
        """Test that default db path is used when not specified."""
        storage = SQLiteStorage()
        assert storage.db_path == Path(SQLiteStorage.DEFAULT_DB_PATH)


class TestSQLiteStorageIntegration:
    """Integration tests for SQLiteStorage with cached_agent_run."""

    @pytest.fixture
    def temp_storage(self):
        """Create a temporary storage for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = SQLiteStorage(db_path=Path(tmpdir) / "test.db")
            yield storage
            storage.close()

    def test_pickle_round_trip(self, temp_storage):
        """Test storing and retrieving pickled data."""
        import pickle

        key = "pickle_key"
        data = {"response": "test", "confidence": 0.95, "nested": [1, 2, 3]}
        value = pickle.dumps(data)

        temp_storage.set(key, value, 3600)
        result = temp_storage.get(key)

        assert result is not None
        unpickled = pickle.loads(result)
        assert unpickled == data
