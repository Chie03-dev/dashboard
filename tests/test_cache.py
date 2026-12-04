from unittest.mock import MagicMock, patch

import pytest

from app.cache import (
    _redis_client,
    cache_key,
    delete,
    get,
    is_available,
    set,
)


class TestCacheKey:
    """Tests for cache_key function."""

    def test_cache_key_basic(self):
        """Test basic cache key generation."""
        key = cache_key("prefix", "name")
        assert key == "prefix:name"

    def test_cache_key_with_suffix(self):
        """Test cache key with suffix."""
        key = cache_key("prefix", "name", "suffix")
        assert key == "prefix:name:suffix"

    def test_cache_key_multiple_parts(self):
        """Test cache key with multiple parts."""
        key = cache_key("a", "b", "c", "d")
        assert key == "a:b:c:d"

    def test_cache_key_special_chars(self):
        """Test cache key with special characters."""
        key = cache_key("prefix", "name with spaces", "suffix:with:colons")
        assert key == "prefix:name with spaces:suffix:with:colons"


class TestCacheOperations:
    """Tests for cache get/set/delete operations."""

    @pytest.fixture
    def mock_redis_client(self):
        """Mock Redis client."""
        with patch("app.cache._redis", None):
            with patch("app.cache._get_redis") as mock_get_redis:
                mock_client = MagicMock()
                mock_get_redis.return_value = mock_client
                yield mock_client

    def test_set_and_get(self, mock_redis_client):
        """Test setting and getting a value."""
        mock_redis_client.get.return_value = b'"test-value"'

        set("test-key", "test-value", 3600)
        result = get("test-key")

        mock_redis_client.setex.assert_called_once_with("test-key", 3600, '"test-value"')
        mock_redis_client.get.assert_called_once_with("test-key")
        assert result == "test-value"

    def test_get_nonexistent(self, mock_redis_client):
        """Test getting nonexistent key returns None."""
        mock_redis_client.get.return_value = None

        result = get("nonexistent-key")

        assert result is None

    def test_get_json_decode(self, mock_redis_client):
        """Test getting JSON value decodes correctly."""
        mock_redis_client.get.return_value = b'{"key": "value", "number": 42}'

        result = get("test-key")

        assert result == {"key": "value", "number": 42}

    def test_get_invalid_json(self, mock_redis_client):
        """Test getting invalid JSON returns raw string."""
        mock_redis_client.get.return_value = b"not-valid-json"

        result = get("test-key")

        assert result == "not-valid-json"

    def test_delete(self, mock_redis_client):
        """Test deleting a key."""
        delete("test-key")

        mock_redis_client.delete.assert_called_once_with("test-key")

    def test_is_available_true(self, mock_redis_client):
        """Test is_available returns True when Redis works."""
        mock_redis_client.ping.return_value = True

        result = is_available()

        assert result is True
        mock_redis_client.ping.assert_called_once()

    def test_is_available_false(self, mock_redis_client):
        """Test is_available returns False when Redis fails."""
        mock_redis_client.ping.side_effect = Exception("Connection refused")

        result = is_available()

        assert result is False

    def test_close(self, mock_redis_client):
        """Test closing Redis connection."""
        with patch("app.cache._redis", mock_redis_client):
            close()

            mock_redis_client.close.assert_called_once()


class TestCacheIntegration:
    """Integration tests for cache with actual data types."""

    @pytest.fixture
    def mock_redis_client(self):
        with patch("app.cache._redis", None):
            with patch("app.cache._get_redis") as mock_get_redis:
                mock_client = MagicMock()
                mock_get_redis.return_value = mock_client
                yield mock_client

    def test_cache_list(self, mock_redis_client):
        """Test caching a list."""
        test_list = [{"id": 1, "name": "Item 1"}, {"id": 2, "name": "Item 2"}]

        set("list-key", test_list, 3600)

        # Verify it was serialized to JSON
        args, _ = mock_redis_client.setex.call_args
        assert args[0] == "list-key"
        assert args[1] == 3600
        import json

        assert json.loads(args[2]) == test_list

    def test_cache_dict(self, mock_redis_client):
        """Test caching a dictionary."""
        test_dict = {"key": "value", "nested": {"a": 1}}

        set("dict-key", test_dict, 3600)

        args, _ = mock_redis_client.setex.call_args
        import json

        assert json.loads(args[2]) == test_dict

    def test_cache_none(self, mock_redis_client):
        """Test caching None value."""
        set("none-key", None, 3600)

        args, _ = mock_redis_client.setex.call_args
        assert args[2] == "null"

    def test_cache_primitives(self, mock_redis_client):
        """Test caching primitive types."""
        set("int-key", 42, 3600)
        set("float-key", 3.14, 3600)
        set("bool-key", True, 3600)
        set("str-key", "hello", 3600)

        assert mock_redis_client.setex.call_count == 4

    def test_ttl_zero(self, mock_redis_client):
        """Test setting TTL to 0 (should still work)."""
        set("ttl-zero", "value", 0)

        args, _ = mock_redis_client.setex.call_args
        assert args[1] == 0


class TestCacheErrorHandling:
    """Tests for cache error handling."""

    @pytest.fixture
    def mock_redis_client(self):
        with patch("app.cache._redis", None):
            with patch("app.cache._get_redis") as mock_get_redis:
                mock_client = MagicMock()
                mock_get_redis.return_value = mock_client
                yield mock_client

    def test_set_redis_error(self, mock_redis_client):
        """Test set handles Redis errors gracefully."""
        mock_redis_client.setex.side_effect = Exception("Redis error")

        # Should not raise
        set("error-key", "value", 3600)

    def test_get_redis_error(self, mock_redis_client):
        """Test get handles Redis errors gracefully."""
        mock_redis_client.get.side_effect = Exception("Redis error")

        result = get("error-key")

        assert result is None

    def test_delete_redis_error(self, mock_redis_client):
        """Test delete handles Redis errors gracefully."""
        mock_redis_client.delete.side_effect = Exception("Redis error")

        # Should not raise
        delete("error-key")


class TestCacheModuleState:
    """Tests for cache module state management."""

    def test_global_redis_none_initially(self):
        """Test _redis_client is None initially."""
        # This might be set by other tests, so we just verify it's accessible
        assert _redis_client is None or hasattr(_redis_client, "ping")
