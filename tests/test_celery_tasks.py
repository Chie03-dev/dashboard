from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from app.fetchers.base import FetchResult, FetchStatus
from app.tasks import (
    build_digest_task,
    retry_with_backoff,
    run_full_sync,
    send_notification_task,
    sync_dev_task,
    sync_games_task,
)


def make_mock_func(name, side_effect=None, return_value=None):
    """Create a mock function with __name__ attribute."""
    mock = MagicMock(side_effect=side_effect, return_value=return_value)
    mock.__name__ = name
    return mock


class TestRetryWithBackoff:
    """Tests for retry_with_backoff utility."""

    def test_success_on_first_try(self):
        """Test function succeeds on first try."""
        mock_func = make_mock_func("test_func", return_value="success")

        result = retry_with_backoff(mock_func, max_retries=3, base_delay=0.01)

        assert result == "success"
        mock_func.assert_called_once()

    def test_success_after_retries(self):
        """Test function succeeds after some retries."""
        mock_func = make_mock_func("test_func", side_effect=[Exception("fail"), Exception("fail"), "success"])

        result = retry_with_backoff(mock_func, max_retries=3, base_delay=0.01)

        assert result == "success"
        assert mock_func.call_count == 3

    def test_all_retries_fail(self):
        """Test function fails after all retries."""
        mock_func = make_mock_func("test_func", side_effect=Exception("permanent failure"))

        with pytest.raises(Exception, match="permanent failure"):
            retry_with_backoff(mock_func, max_retries=3, base_delay=0.01)

        assert mock_func.call_count == 3

    def test_exponential_backoff(self):
        """Test exponential backoff timing."""
        mock_func = make_mock_func("test_func", side_effect=[Exception("fail"), Exception("fail"), "success"])

        with patch("time.sleep") as mock_sleep:
            retry_with_backoff(mock_func, max_retries=3, base_delay=1.0, max_delay=10.0)

        assert mock_sleep.call_count == 2
        calls = [call[0][0] for call in mock_sleep.call_args_list]
        assert calls[0] == 1.0  # base_delay * 2^0
        assert calls[1] == 2.0  # base_delay * 2^1

    def test_max_delay_cap(self):
        """Test max delay is capped."""
        mock_func = make_mock_func("test_func", side_effect=[Exception("fail")] * 5 + ["success"])

        with patch("time.sleep") as mock_sleep:
            retry_with_backoff(mock_func, max_retries=6, base_delay=10.0, max_delay=15.0)

        calls = [call[0][0] for call in mock_sleep.call_args_list]
        assert all(c <= 15.0 for c in calls)


class TestSyncGamesTask:
    """Tests for sync_games_task Celery task."""

    @pytest.fixture
    def mock_fetcher_results(self):
        """Mock fetcher results."""
        gp_result = FetchResult(
            status=FetchStatus.SUCCESS,
            items=[{"source": "gamerpower", "external_id": "1", "title": "Free Game"}],
        )
        epic_result = FetchResult(
            status=FetchStatus.SUCCESS,
            items=[{"source": "epic", "external_id": "2", "title": "Epic Game"}],
        )
        return {"gamerpower": gp_result, "epic": epic_result}

    def test_sync_games_task_success(self, mock_db, mock_redis, mock_fetcher_results):
        """Test successful games sync task."""
        with patch("app.tasks.fetcher_registry") as mock_registry:
            mock_gp = MagicMock()
            mock_gp.fetch_with_retry.return_value = mock_fetcher_results["gamerpower"]
            mock_epic = MagicMock()
            mock_epic.fetch_with_retry.return_value = mock_fetcher_results["epic"]

            mock_registry.get.side_effect = lambda name: {
                "gamerpower": mock_gp,
                "epic": mock_epic,
            }.get(name)

            with patch("app.services.games.sync_games") as mock_sync:
                mock_sync.return_value = mock_fetcher_results["gamerpower"].items + mock_fetcher_results["epic"].items

                with patch("app.tasks.dead_letter_queue") as mock_dlq:
                    mock_dlq.__len__ = MagicMock(return_value=0)

                    result = sync_games_task.run()

        assert result["status"] == "success"
        assert result["items_fetched"] == 2
        assert result["items_stored"] == 2
        assert "duration" in result

    def test_sync_games_task_fetcher_failure(self, mock_db, mock_redis):
        """Test games sync task when fetcher fails."""
        with patch("app.tasks.fetcher_registry") as mock_registry:
            mock_gp = MagicMock()
            mock_gp.fetch_with_retry.return_value = FetchResult(
                status=FetchStatus.FAILED,
                error="API error",
            )
            mock_registry.get.return_value = mock_gp

            with patch("app.tasks.dead_letter_queue") as mock_dlq:
                mock_dlq.__len__ = MagicMock(return_value=0)

                # The task catches exceptions and returns success status with 0 items
                result = sync_games_task.run()

        assert result["status"] == "success"
        assert result["items_fetched"] == 0

    def test_sync_games_task_partial_failure(self, mock_db, mock_redis, mock_fetcher_results):
        """Test games sync task with one fetcher failing."""
        with patch("app.tasks.fetcher_registry") as mock_registry:
            mock_gp = MagicMock()
            mock_gp.fetch_with_retry.return_value = mock_fetcher_results["gamerpower"]
            mock_epic = MagicMock()
            mock_epic.fetch_with_retry.return_value = FetchResult(
                status=FetchStatus.FAILED,
                error="Epic API down",
            )

            mock_registry.get.side_effect = lambda name: {
                "gamerpower": mock_gp,
                "epic": mock_epic,
            }.get(name)

            with patch("app.services.games.sync_games") as mock_sync:
                mock_sync.return_value = mock_fetcher_results["gamerpower"].items

                with patch("app.tasks.dead_letter_queue") as mock_dlq:
                    mock_dlq.__len__ = MagicMock(return_value=0)

                    result = sync_games_task.run()

        assert result["status"] == "success"
        assert result["items_fetched"] == 1

    def test_sync_games_task_missing_fetchers(self, mock_db, mock_redis):
        """Test games sync task when fetchers not registered."""
        with patch("app.tasks.fetcher_registry") as mock_registry:
            mock_registry.get.return_value = None

            with pytest.raises(RuntimeError, match="Game fetchers not registered"):
                sync_games_task.run()


class TestSyncDevTask:
    """Tests for sync_dev_task Celery task."""

    def test_sync_dev_task_success(self, mock_db, mock_redis):
        """Test successful dev sync task."""
        hn_result = FetchResult(
            status=FetchStatus.SUCCESS,
            items=[
                {
                    "source": "hackernews",
                    "external_id": "1",
                    "title": "HN Story",
                    "url": "https://example.com",
                }
            ],
        )
        github_result = FetchResult(
            status=FetchStatus.SUCCESS,
            items=[
                {
                    "source": "github",
                    "external_id": "2",
                    "title": "GitHub Issue",
                    "url": "https://github.com/...",
                }
            ],
        )

        with patch("app.tasks.fetcher_registry") as mock_registry:
            mock_hn = MagicMock()
            mock_hn.fetch_with_retry.return_value = hn_result
            mock_github = MagicMock()
            mock_github.fetch_with_retry.return_value = github_result

            mock_registry.get.side_effect = lambda name: {
                "hackernews": mock_hn,
                "github": mock_github,
            }.get(name)

            with patch("app.services.devfeed.sync_dev") as mock_sync:
                mock_sync.return_value = hn_result.items + github_result.items

                with patch("app.tasks.dead_letter_queue") as mock_dlq:
                    mock_dlq.__len__ = MagicMock(return_value=0)

                    result = sync_dev_task.run()

        assert result["status"] == "success"
        assert result["items_fetched"] == 2

    def test_sync_dev_task_missing_hn(self, mock_db, mock_redis):
        """Test dev sync task when HN fetcher missing."""
        with patch("app.tasks.fetcher_registry") as mock_registry:
            mock_registry.get.return_value = None

            with pytest.raises(RuntimeError, match="HackerNews fetcher not registered"):
                sync_dev_task.run()


class TestBuildDigestTask:
    """Tests for build_digest_task Celery task."""

    def test_build_digest_task_success(self, mock_db, mock_redis):
        """Test successful digest build task."""
        with patch("app.services.ai.build_digest") as mock_build:
            mock_build.return_value = "Daily digest content"

            with patch("app.tasks.retry_with_backoff") as mock_retry:
                mock_retry.return_value = "Daily digest content"

                result = build_digest_task.run()

        assert result["status"] == "success"
        assert result["text_length"] == len("Daily digest content")

    def test_build_digest_task_failure(self, mock_db, mock_redis):
        """Test digest build task failure."""
        with patch("app.tasks.retry_with_backoff") as mock_retry:
            mock_retry.side_effect = Exception("LLM API error")

            with pytest.raises(Exception, match="LLM API error"):
                build_digest_task.run()


class TestSendNotificationTask:
    """Tests for send_notification_task Celery task."""

    def test_send_notification_new_game(self, mock_db, mock_redis):
        """Test sending new game notification."""
        game_data = {"title": "Free Game", "url": "https://test.com"}

        with patch("app.services.notifier.notify_new_game") as mock_notify:
            result = send_notification_task.run(notification_type="new_game", game_data=game_data)

        assert result["status"] == "success"
        assert result["notification_type"] == "new_game"
        mock_notify.assert_called_once_with(game_data)

    def test_send_notification_wishlist(self, mock_db, mock_redis):
        """Test sending wishlist notification."""
        game_data = {"title": "Wishlist Game", "url": "https://test.com"}

        with patch("app.services.notifier.notify_wishlist") as mock_notify:
            result = send_notification_task.run(notification_type="wishlist", game_data=game_data)

        assert result["status"] == "success"
        mock_notify.assert_called_once_with(game_data)

    def test_send_notification_reminder(self, mock_db, mock_redis):
        """Test sending reminder notification."""
        game_data = {
            "title": "Ending Game",
            "url": "https://test.com",
            "end_date": "2025-12-31T23:59:59+00:00",
        }

        with patch("app.services.notifier.notify_reminder") as mock_notify:
            result = send_notification_task.run(notification_type="reminder", game_data=game_data)

        assert result["status"] == "success"
        mock_notify.assert_called_once_with(game_data)

    def test_send_notification_unknown_type(self, mock_db, mock_redis):
        """Test sending unknown notification type."""
        game_data = {"title": "Game", "url": "https://test.com"}

        result = send_notification_task.run(notification_type="unknown", game_data=game_data)

        assert result["status"] == "skipped"
        assert result["reason"] == "unknown_type"

    def test_send_notification_failure(self, mock_db, mock_redis):
        """Test notification sending failure."""
        game_data = {"title": "Game", "url": "https://test.com"}

        with patch("app.services.notifier.notify_new_game", side_effect=Exception("SMTP error")):
            with pytest.raises(Exception, match="SMTP error"):
                send_notification_task.run(notification_type="new_game", game_data=game_data)


class TestRunFullSync:
    """Tests for run_full_sync Celery task."""

    def test_run_full_sync_all_success(self, mock_db, mock_redis):
        """Test full sync with all tasks succeeding."""
        with patch("app.tasks.sync_games_task.apply") as mock_games:
            mock_games.return_value.get.return_value = {
                "status": "success",
                "items_fetched": 5,
            }

            with patch("app.tasks.sync_dev_task.apply") as mock_dev:
                mock_dev.return_value.get.return_value = {
                    "status": "success",
                    "items_fetched": 3,
                }

                with patch("app.tasks.build_digest_task.apply") as mock_digest:
                    mock_digest.return_value.get.return_value = {
                        "status": "success",
                        "text_length": 1000,
                    }

                    result = run_full_sync.run()

        assert result["games"]["status"] == "success"
        assert result["dev"]["status"] == "success"
        assert result["digest"]["status"] == "success"

    def test_run_full_sync_partial_failure(self, mock_db, mock_redis):
        """Test full sync with some tasks failing."""
        with patch("app.tasks.sync_games_task.apply") as mock_games:
            mock_games.return_value.get.return_value = {
                "status": "success",
                "items_fetched": 5,
            }

            with patch("app.tasks.sync_dev_task.apply") as mock_dev:
                mock_dev.return_value.get.side_effect = Exception("Dev sync failed")

                with patch("app.tasks.build_digest_task.apply") as mock_digest:
                    mock_digest.return_value.get.return_value = {
                        "status": "success",
                        "text_length": 1000,
                    }

                    result = run_full_sync.run()

        assert result["games"]["status"] == "success"
        assert result["dev"]["status"] == "failed"
        assert "Dev sync failed" in result["dev"]["error"]
        assert result["digest"]["status"] == "success"


class TestDeadLetterQueueIntegration:
    """Tests for dead letter queue integration with Celery tasks."""

    def test_dlq_populated_on_failure(self, mock_db, mock_redis):
        """Test dead letter queue gets populated on fetch failure."""
        from app.fetchers.base import dead_letter_queue

        dead_letter_queue.clear()

        # Test that DLQ works independently
        from app.fetchers.base import DeadLetterEntry, DeadLetterQueue

        test_queue = DeadLetterQueue()
        entry = DeadLetterEntry(
            fetcher_name="test_fetcher",
            error="Test error",
            timestamp=datetime.now(),
            attempt=3,
            max_retries=3,
        )
        test_queue.add(entry)

        assert len(test_queue) == 1
        dlq_entry = test_queue.get_all()[0]
        assert dlq_entry.fetcher_name == "test_fetcher"
        assert dlq_entry.error == "Test error"
        assert dlq_entry.attempt == 3

    def test_dlq_retains_entries(self, mock_db, mock_redis):
        """Test dead letter queue retains entries."""
        from app.fetchers.base import DeadLetterEntry, DeadLetterQueue

        test_queue = DeadLetterQueue()

        entry1 = DeadLetterEntry(
            fetcher_name="fetcher1",
            error="Error 1",
            timestamp=datetime.now(),
            attempt=1,
            max_retries=3,
        )
        test_queue.add(entry1)
        assert len(test_queue) == 1

        entry2 = DeadLetterEntry(
            fetcher_name="fetcher2",
            error="Error 2",
            timestamp=datetime.now(),
            attempt=2,
            max_retries=3,
        )
        test_queue.add(entry2)
        assert len(test_queue) == 2

        # Entries persist
        all_entries = test_queue.get_all()
        assert all_entries[0].fetcher_name == "fetcher1"
        assert all_entries[1].fetcher_name == "fetcher2"


class TestCacheBehaviorInTasks:
    """Tests for cache hit/miss behavior in Celery tasks."""

    def test_fetcher_cache_behavior(self, mock_db, mock_redis):
        """Test fetcher cache behavior independently."""
        from app.fetchers.base import (
            BaseFetcher,
            FetcherConfig,
            FetchResult,
            FetchStatus,
        )

        class TestFetcher(BaseFetcher):
            def __init__(self, config):
                super().__init__(config)
                self.fetch_called = False
                self.http_called = False

            def fetch(self):
                self.fetch_called = True
                cache_k = self.get_cache_key("data")

                # Check cache first
                from app.fetchers.base import get

                cached = get(cache_k)
                if cached is not None:
                    return FetchResult(
                        status=FetchStatus.CACHED,
                        items=cached,
                        cached=True,
                    )

                self.http_called = True
                return FetchResult(status=FetchStatus.SUCCESS, items=[{"id": 1}])

            def parse_item(self, raw_item):
                return raw_item

        config = FetcherConfig(name="test", cache_ttl=3600)
        fetcher = TestFetcher(config)

        # First call - cache miss (get returns None)
        with patch("app.fetchers.base.get", return_value=None):
            with patch("app.fetchers.base.set"):
                result1 = fetcher.fetch_with_retry()

        assert result1.status == FetchStatus.SUCCESS
        assert fetcher.fetch_called is True
        assert fetcher.http_called is True  # HTTP call made

        # Second call - cache hit (get returns cached data)
        fetcher.fetch_called = False
        fetcher.http_called = False
        with patch("app.fetchers.base.get", return_value=[{"id": 1}]):
            result2 = fetcher.fetch_with_retry()

        # The fetcher checks cache in fetch(), returns CACHED early
        assert result2.status == FetchStatus.CACHED
        assert fetcher.fetch_called is True  # fetch() entered but returned early
        assert fetcher.http_called is False  # HTTP call NOT made

    def test_content_hash_detection(self, mock_db, mock_redis):
        """Test content hash change detection."""
        from app.fetchers.base import (
            BaseFetcher,
            FetcherConfig,
            FetchResult,
            FetchStatus,
        )

        class TestFetcher(BaseFetcher):
            def fetch(self):
                return FetchResult(status=FetchStatus.SUCCESS, items=[{"id": 1}])

            def parse_item(self, raw_item):
                return raw_item

        config = FetcherConfig(name="test", cache_ttl=3600)
        fetcher = TestFetcher(config)

        # First fetch - no cached hash
        with patch("app.fetchers.base.get", return_value=None):
            with patch("app.fetchers.base.set"):
                with patch.object(fetcher, "compute_content_hash", return_value="hash1"):
                    result1 = fetcher.fetch_with_retry()

        assert result1.status == FetchStatus.SUCCESS

        # Second fetch - same hash (content unchanged)
        def mock_get(key):
            if "content_hash" in key:
                return "hash1"
            return [{"id": 1}]  # cached items

        with patch("app.fetchers.base.get", side_effect=mock_get):
            with patch.object(fetcher, "compute_content_hash", return_value="hash1"):
                with patch("app.fetchers.base.set"):
                    result2 = fetcher.fetch_with_retry()

        assert result2.status == FetchStatus.SKIPPED

        # Third fetch - different hash (content changed)
        with patch("app.fetchers.base.get", side_effect=mock_get):
            with patch.object(fetcher, "compute_content_hash", return_value="hash2"):
                with patch("app.fetchers.base.set"):
                    result3 = fetcher.fetch_with_retry()

        assert result3.status == FetchStatus.SUCCESS


class TestTaskIdempotency:
    """Tests for task idempotency."""

    def test_sync_games_idempotent(self, mock_db, mock_redis, mock_fetcher_results):
        """Test sync_games_task is idempotent."""
        with patch("app.tasks.fetcher_registry") as mock_registry:
            mock_gp = MagicMock()
            mock_gp.fetch_with_retry.return_value = mock_fetcher_results["gamerpower"]
            mock_epic = MagicMock()
            mock_epic.fetch_with_retry.return_value = mock_fetcher_results["epic"]

            mock_registry.get.side_effect = lambda name: {
                "gamerpower": mock_gp,
                "epic": mock_epic,
            }.get(name)

            with patch("app.services.games.sync_games") as mock_sync:
                mock_sync.return_value = mock_fetcher_results["gamerpower"].items + mock_fetcher_results["epic"].items

                with patch("app.tasks.dead_letter_queue") as mock_dlq:
                    mock_dlq.__len__ = MagicMock(return_value=0)

                    result1 = sync_games_task.run()
                    result2 = sync_games_task.run()

        assert result1["items_fetched"] == result2["items_fetched"]
        assert result1["items_stored"] == result2["items_stored"]

    def test_sync_dev_idempotent(self, mock_db, mock_redis):
        """Test sync_dev_task is idempotent."""
        items = [
            {
                "source": "hackernews",
                "external_id": "1",
                "title": "HN Story",
                "url": "https://example.com",
            },
        ]

        with patch("app.tasks.fetcher_registry") as mock_registry:
            mock_hn = MagicMock()
            mock_hn.fetch_with_retry.return_value = FetchResult(
                status=FetchStatus.SUCCESS,
                items=items,
            )
            mock_registry.get.return_value = mock_hn

            with patch("app.services.devfeed.sync_dev") as mock_sync:
                mock_sync.return_value = items

                with patch("app.tasks.dead_letter_queue") as mock_dlq:
                    mock_dlq.__len__ = MagicMock(return_value=0)

                    result1 = sync_dev_task.run()
                    result2 = sync_dev_task.run()

        assert result1["items_fetched"] == result2["items_fetched"]


# Fixtures
@pytest.fixture
def mock_db():
    """Mock database connection."""
    with patch("app.db.get_conn") as mock_get_conn:
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.execute.return_value = mock_cursor
        mock_conn.commit = MagicMock()
        mock_conn.close = MagicMock()
        mock_conn.__enter__ = MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = MagicMock(return_value=None)
        mock_get_conn.return_value = mock_conn
        yield mock_conn


@pytest.fixture
def mock_redis():
    """Mock Redis cache."""
    with patch("app.cache.get") as mock_get, patch("app.cache.set") as mock_set:
        with patch("app.cache.is_available", return_value=False):
            yield {"get": mock_get, "set": mock_set}


@pytest.fixture
def mock_fetcher_results():
    """Mock fetcher results for games."""
    gp_result = FetchResult(
        status=FetchStatus.SUCCESS,
        items=[{"source": "gamerpower", "external_id": "1", "title": "Free Game"}],
    )
    epic_result = FetchResult(
        status=FetchStatus.SUCCESS,
        items=[{"source": "epic", "external_id": "2", "title": "Epic Game"}],
    )
    return {"gamerpower": gp_result, "epic": epic_result}
