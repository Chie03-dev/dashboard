from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from app.fetchers.base import (
    BaseFetcher,
    DeadLetterEntry,
    DeadLetterQueue,
    FetcherConfig,
    FetcherRegistry,
    FetchResult,
    FetchStatus,
    fetcher_registry,
)


class TestFetchResult:
    """Tests for FetchResult dataclass."""

    def test_default_values(self):
        result = FetchResult(status=FetchStatus.SUCCESS)
        assert result.status == FetchStatus.SUCCESS
        assert result.items == []
        assert result.error is None
        assert result.etag is None
        assert result.last_modified is None
        assert result.content_hash is None
        assert result.cached is False
        assert result.duration_ms == 0.0

    def test_custom_values(self):
        result = FetchResult(
            status=FetchStatus.FAILED,
            items=[{"id": 1}],
            error="Test error",
            etag="abc123",
            last_modified="Mon, 01 Jan 2024 00:00:00 GMT",
            content_hash="hash123",
            cached=True,
            duration_ms=150.5,
        )
        assert result.status == FetchStatus.FAILED
        assert result.items == [{"id": 1}]
        assert result.error == "Test error"
        assert result.etag == "abc123"
        assert result.last_modified == "Mon, 01 Jan 2024 00:00:00 GMT"
        assert result.content_hash == "hash123"
        assert result.cached is True
        assert result.duration_ms == 150.5


class TestFetcherConfig:
    """Tests for FetcherConfig dataclass."""

    def test_default_values(self):
        config = FetcherConfig(name="test")
        assert config.name == "test"
        assert config.enabled is True
        assert config.rate_limit == 10
        assert config.rate_period == 60.0
        assert config.timeout == 20
        assert config.cache_ttl == 3600
        assert config.retry_count == 3
        assert config.retry_base_delay == 2.0
        assert config.circuit_breaker_threshold == 5
        assert config.circuit_breaker_timeout == 60.0
        assert config.extra == {}

    def test_custom_values(self):
        config = FetcherConfig(
            name="custom",
            enabled=False,
            rate_limit=20,
            rate_period=30.0,
            timeout=30,
            cache_ttl=1800,
            retry_count=5,
            retry_base_delay=1.0,
            circuit_breaker_threshold=3,
            circuit_breaker_timeout=30.0,
            extra={"key": "value"},
        )
        assert config.name == "custom"
        assert config.enabled is False
        assert config.rate_limit == 20
        assert config.rate_period == 30.0
        assert config.timeout == 30
        assert config.cache_ttl == 1800
        assert config.retry_count == 5
        assert config.retry_base_delay == 1.0
        assert config.circuit_breaker_threshold == 3
        assert config.circuit_breaker_timeout == 30.0
        assert config.extra == {"key": "value"}


class TestDeadLetterEntry:
    """Tests for DeadLetterEntry dataclass."""

    def test_default_values(self):
        entry = DeadLetterEntry(
            fetcher_name="test",
            error="Test error",
            timestamp=datetime.now(),
            attempt=3,
            max_retries=3,
        )
        assert entry.fetcher_name == "test"
        assert entry.error == "Test error"
        assert entry.attempt == 3
        assert entry.max_retries == 3
        assert entry.payload == {}
        assert len(entry.id) == 8  # UUID truncated to 8 chars

    def test_custom_payload(self):
        entry = DeadLetterEntry(
            fetcher_name="test",
            error="Test error",
            timestamp=datetime.now(),
            attempt=3,
            max_retries=3,
            payload={"custom": "data"},
        )
        assert entry.payload == {"custom": "data"}


class TestDeadLetterQueue:
    """Tests for DeadLetterQueue."""

    def test_add_and_get_all(self):
        queue = DeadLetterQueue()
        entry1 = DeadLetterEntry(
            fetcher_name="fetcher1",
            error="Error 1",
            timestamp=datetime.now(),
            attempt=1,
            max_retries=3,
        )
        entry2 = DeadLetterEntry(
            fetcher_name="fetcher2",
            error="Error 2",
            timestamp=datetime.now(),
            attempt=2,
            max_retries=3,
        )

        queue.add(entry1)
        queue.add(entry2)

        all_entries = queue.get_all()
        assert len(all_entries) == 2
        assert all_entries[0].fetcher_name == "fetcher1"
        assert all_entries[1].fetcher_name == "fetcher2"

    def test_max_size_limit(self):
        queue = DeadLetterQueue(max_size=2)
        for i in range(3):
            entry = DeadLetterEntry(
                fetcher_name=f"fetcher{i}",
                error=f"Error {i}",
                timestamp=datetime.now(),
                attempt=1,
                max_retries=3,
            )
            queue.add(entry)

        all_entries = queue.get_all()
        assert len(all_entries) == 2
        assert all_entries[0].fetcher_name == "fetcher1"
        assert all_entries[1].fetcher_name == "fetcher2"

    def test_remove_entry(self):
        queue = DeadLetterQueue()
        entry = DeadLetterEntry(
            fetcher_name="test",
            error="Error",
            timestamp=datetime.now(),
            attempt=1,
            max_retries=3,
        )
        queue.add(entry)

        result = queue.remove(entry.id)
        assert result is True
        assert len(queue) == 0

        # Try to remove non-existent
        result = queue.remove("non-existent")
        assert result is False

    def test_clear(self):
        queue = DeadLetterQueue()
        entry = DeadLetterEntry(
            fetcher_name="test",
            error="Error",
            timestamp=datetime.now(),
            attempt=1,
            max_retries=3,
        )
        queue.add(entry)
        queue.clear()
        assert len(queue) == 0

    def test_len(self):
        queue = DeadLetterQueue()
        assert len(queue) == 0

        entry = DeadLetterEntry(
            fetcher_name="test",
            error="Error",
            timestamp=datetime.now(),
            attempt=1,
            max_retries=3,
        )
        queue.add(entry)
        assert len(queue) == 1


class TestFetcherRegistry:
    """Tests for FetcherRegistry."""

    def test_register_and_get(self):
        registry = FetcherRegistry()

        class TestFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {"parsed": True}

        config = FetcherConfig(name="test_fetcher", enabled=True)
        registry.register(TestFetcher, config)

        fetcher = registry.get("test_fetcher")
        assert fetcher is not None
        assert isinstance(fetcher, TestFetcher)
        assert fetcher.config.name == "test_fetcher"

    def test_register_disabled(self):
        registry = FetcherRegistry()

        class TestFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {"parsed": True}

        config = FetcherConfig(name="disabled_fetcher", enabled=False)
        registry.register(TestFetcher, config)

        fetcher = registry.get("disabled_fetcher")
        assert fetcher is None

    def test_get_all(self):
        registry = FetcherRegistry()

        class TestFetcher1(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        class TestFetcher2(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        registry.register(TestFetcher1, FetcherConfig(name="fetcher1", enabled=True))
        registry.register(TestFetcher2, FetcherConfig(name="fetcher2", enabled=True))

        all_fetchers = registry.get_all()
        assert len(all_fetchers) == 2

    def test_get_enabled(self):
        registry = FetcherRegistry()

        class TestFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        registry.register(TestFetcher, FetcherConfig(name="enabled", enabled=True))
        registry.register(TestFetcher, FetcherConfig(name="disabled", enabled=False))

        enabled = registry.get_enabled()
        assert len(enabled) == 1
        assert enabled[0].config.name == "enabled"

    def test_get_config(self):
        registry = FetcherRegistry()

        class TestFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        config = FetcherConfig(name="test", enabled=True, rate_limit=50)
        registry.register(TestFetcher, config)

        retrieved = registry.get_config("test")
        assert retrieved is not None
        assert retrieved.rate_limit == 50

        # Non-existent
        assert registry.get_config("non-existent") is None

    def test_run_all(self):
        registry = FetcherRegistry()

        class SuccessFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[{"id": 1}])

            def parse_item(self, raw_item):
                return {"id": 1}

        class FailFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.FAILED, error="Test error")

            def parse_item(self, raw_item):
                return {}

        registry.register(SuccessFetcher, FetcherConfig(name="success", enabled=True))
        registry.register(FailFetcher, FetcherConfig(name="fail", enabled=True))

        results = registry.run_all()

        assert "success" in results
        assert results["success"].status == FetchStatus.SUCCESS
        assert results["success"].items == [{"id": 1}]

        assert "fail" in results
        assert results["fail"].status == FetchStatus.FAILED
        assert results["fail"].error == "Test error"

    def test_close_all(self):
        registry = FetcherRegistry()

        class TestFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        registry.register(TestFetcher, FetcherConfig(name="test", enabled=True))

        # Mock the client close method
        fetcher = registry.get("test")
        fetcher.client.close = MagicMock()

        registry.close_all()

        fetcher.client.close.assert_called_once()
        assert len(registry._fetchers) == 0
        assert len(registry._configs) == 0


class TestBaseFetcher:
    """Tests for BaseFetcher abstract class."""

    def test_abstract_methods(self):
        """Test that BaseFetcher cannot be instantiated directly."""
        config = FetcherConfig(name="test")

        with pytest.raises(TypeError):
            BaseFetcher(config)

    def test_conditional_headers(self):
        """Test conditional header generation."""

        class ConcreteFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        config = FetcherConfig(name="test")
        fetcher = ConcreteFetcher(config)

        # No headers initially
        headers = fetcher._get_conditional_headers()
        assert headers == {}

        # Set ETag
        fetcher.set_etag("abc123")
        headers = fetcher._get_conditional_headers()
        assert headers["If-None-Match"] == "abc123"

        # Set Last-Modified
        fetcher.set_last_modified("Mon, 01 Jan 2024 00:00:00 GMT")
        headers = fetcher._get_conditional_headers()
        assert headers["If-None-Match"] == "abc123"
        assert headers["If-Modified-Since"] == "Mon, 01 Jan 2024 00:00:00 GMT"

    def test_update_conditional_state(self):
        """Test updating conditional state from response."""

        class ConcreteFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        config = FetcherConfig(name="test")
        fetcher = ConcreteFetcher(config)

        # Mock response with headers
        mock_response = MagicMock()
        mock_response.headers = {
            "ETag": "new-etag",
            "Last-Modified": "Tue, 02 Jan 2024 00:00:00 GMT",
        }

        fetcher._update_conditional_state(mock_response)

        assert fetcher.get_etag() == "new-etag"
        assert fetcher.get_last_modified() == "Tue, 02 Jan 2024 00:00:00 GMT"

    def test_compute_content_hash(self):
        """Test content hash computation."""

        class ConcreteFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        config = FetcherConfig(name="test")
        fetcher = ConcreteFetcher(config)

        items = [
            {"id": 1, "name": "Item 1"},
            {"id": 2, "name": "Item 2"},
        ]

        hash1 = fetcher.compute_content_hash(items)
        hash2 = fetcher.compute_content_hash(items)
        hash3 = fetcher.compute_content_hash([{"id": 3}])

        assert hash1 == hash2  # Same items = same hash
        assert hash1 != hash3  # Different items = different hash
        assert len(hash1) == 16  # Truncated SHA256

    def test_is_content_changed(self):
        """Test content change detection."""

        class ConcreteFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        config = FetcherConfig(name="test")
        fetcher = ConcreteFetcher(config)

        # No cached hash - should be changed
        with patch("app.fetchers.base.get", return_value=None):
            assert fetcher.is_content_changed("hash123") is True

        # Same hash - not changed
        with patch("app.fetchers.base.get", return_value="hash123"):
            assert fetcher.is_content_changed("hash123") is False

        # Different hash - changed
        with patch("app.fetchers.base.get", return_value="different-hash"):
            assert fetcher.is_content_changed("hash123") is True

    def test_store_content_hash(self):
        """Test storing content hash."""

        class ConcreteFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        config = FetcherConfig(name="test", cache_ttl=3600)
        fetcher = ConcreteFetcher(config)

        with patch("app.fetchers.base.set") as mock_set:
            fetcher.store_content_hash("hash123")

            mock_set.assert_called_once()
            args, _kwargs = mock_set.call_args
            assert "fetcher" in args[0]
            assert "test" in args[0]
            assert "content_hash" in args[0]
            assert args[1] == "hash123"
            assert args[2] == 3600

    def test_fetch_with_retry_success(self):
        """Test successful fetch with retry."""

        class ConcreteFetcher(BaseFetcher):
            def __init__(self, config):
                super().__init__(config)
                self.call_count = 0

            def fetch(self):
                self.call_count += 1
                if self.call_count < 2:
                    raise Exception("Temporary error")
                return FetchResult(status=FetchStatus.SUCCESS, items=[{"id": 1}])

            def parse_item(self, raw_item):
                return raw_item

        config = FetcherConfig(name="test", retry_count=3, retry_base_delay=0.01)
        fetcher = ConcreteFetcher(config)

        with patch("time.sleep") as mock_sleep:
            result = fetcher.fetch_with_retry()

        assert result.status == FetchStatus.SUCCESS
        assert result.items == [{"id": 1}]
        assert fetcher.call_count == 2
        mock_sleep.assert_called_once()

    def test_fetch_with_retry_all_fail(self):
        """Test fetch fails after all retries."""

        class ConcreteFetcher(BaseFetcher):
            def fetch(self):
                raise Exception("Permanent error")

            def parse_item(self, raw_item):
                return {}

        config = FetcherConfig(name="test", retry_count=3, retry_base_delay=0.01)
        fetcher = ConcreteFetcher(config)

        with patch("time.sleep"):
            result = fetcher.fetch_with_retry()

        assert result.status == FetchStatus.FAILED
        assert result.error == "Permanent error"

        # Check dead letter queue
        from app.fetchers.base import dead_letter_queue

        assert len(dead_letter_queue) == 1
        entry = dead_letter_queue.get_all()[0]
        assert entry.fetcher_name == "test"
        assert entry.error == "Permanent error"
        assert entry.attempt == 3

    def test_fetch_with_retry_content_unchanged(self):
        """Test fetch returns SKIPPED when content unchanged."""

        class ConcreteFetcher(BaseFetcher):
            def __init__(self, config):
                super().__init__(config)
                self.call_count = 0

            def fetch(self):
                self.call_count += 1
                return FetchResult(status=FetchStatus.SUCCESS, items=[{"id": 1}])

            def parse_item(self, raw_item):
                return raw_item

        config = FetcherConfig(name="test", retry_count=3, cache_ttl=3600)
        fetcher = ConcreteFetcher(config)

        # Mock cache to return same hash
        with patch("app.fetchers.base.get", return_value="same-hash"):
            with patch.object(fetcher, "compute_content_hash", return_value="same-hash"):
                result = fetcher.fetch_with_retry()

        assert result.status == FetchStatus.SKIPPED
        assert result.items == []

    def test_close(self):
        """Test closing fetcher closes client."""

        class ConcreteFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[])

            def parse_item(self, raw_item):
                return {}

        config = FetcherConfig(name="test")
        fetcher = ConcreteFetcher(config)
        fetcher.client.close = MagicMock()

        fetcher.close()

        fetcher.client.close.assert_called_once()


class TestGlobalRegistry:
    """Tests for global fetcher_registry instance."""

    def test_registry_exists(self):
        assert fetcher_registry is not None
        assert isinstance(fetcher_registry, FetcherRegistry)


class TestFetchStatus:
    """Tests for FetchStatus enum."""

    def test_values(self):
        assert FetchStatus.SUCCESS.value == "success"
        assert FetchStatus.FAILED.value == "failed"
        assert FetchStatus.SKIPPED.value == "skipped"
        assert FetchStatus.CACHED.value == "cached"
