from unittest.mock import MagicMock, patch

import pytest

from app.fetchers.base import FetcherConfig, FetchStatus
from app.fetchers.hackernews import HackerNewsFetcher


class TestHackerNewsFetcher:
    """Tests for HackerNewsFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="hackernews",
            enabled=True,
            rate_limit=30,
            rate_period=60.0,
            cache_ttl=1800,
            extra={"base_url": "https://hacker-news.firebaseio.com", "limit": 15},
        )
        return HackerNewsFetcher(config)

    def test_fetch_success(self, fetcher):
        """Test successful fetch of HN stories."""
        # Mock top stories IDs
        top_stories = [1001, 1002, 1003, 1004, 1005]

        # Mock item responses
        def mock_item_response(item_id):
            if item_id == 1001:
                return {
                    "id": 1001,
                    "title": "Story 1",
                    "url": "https://example.com/1",
                    "type": "story",
                }
            elif item_id == 1002:
                return {
                    "id": 1002,
                    "title": "Story 2",
                    "url": "https://example.com/2",
                    "type": "story",
                }
            elif item_id == 1003:
                return {"id": 1003, "title": "Story 3", "type": "story"}  # No URL
            elif item_id == 1004:
                return {"id": 1004, "type": "job"}  # Not a story
            return {
                "id": item_id,
                "title": f"Story {item_id}",
                "url": f"https://example.com/{item_id}",
                "type": "story",
            }

        call_count = [0]

        def mock_get(url):
            call_count[0] += 1
            if url == "/v0/topstories.json":
                return MagicMock(status_code=200, json=lambda: top_stories, headers={})
            else:
                # Extract item ID from URL
                item_id = int(url.split("/")[-1].replace(".json", ""))
                return MagicMock(
                    status_code=200,
                    json=lambda: mock_item_response(item_id),
                    headers={},
                )

        fetcher.client.get = MagicMock(side_effect=mock_get)

        with patch("app.fetchers.hackernews.get", return_value=None):
            with patch("app.fetchers.hackernews.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 3  # 1001, 1002, 1003 (1004 is job, 1005 not fetched due to limit)

        # Check first item
        assert result.items[0]["source"] == "hackernews"
        assert result.items[0]["external_id"] == "1001"
        assert result.items[0]["title"] == "Story 1"
        assert result.items[0]["url"] == "https://example.com/1"

        # Check item without URL gets HN URL
        assert result.items[2]["url"] == "https://news.ycombinator.com/item?id=1003"

    def test_fetch_cached(self, fetcher):
        """Test fetch returns cached data."""
        cached_items = [
            {
                "source": "hackernews",
                "external_id": "1",
                "title": "Cached",
                "url": "https://example.com",
            }
        ]

        with patch("app.fetchers.hackernews.get", return_value=cached_items):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.items == cached_items
        assert result.cached is True

    def test_fetch_skips_non_stories(self, fetcher):
        """Test that non-story types are skipped."""
        top_stories = [1001, 1002]

        def mock_get(url):
            if url == "/v0/topstories.json":
                return MagicMock(status_code=200, json=lambda: top_stories, headers={})
            elif "/v0/item/1001.json" in url:
                return MagicMock(
                    status_code=200,
                    json=lambda: {"id": 1001, "title": "Job Post", "type": "job"},
                    headers={},
                )
            elif "/v0/item/1002.json" in url:
                return MagicMock(
                    status_code=200,
                    json=lambda: {"id": 1002, "title": "Poll", "type": "poll"},
                    headers={},
                )
            return MagicMock(status_code=200, json=dict, headers={})

        fetcher.client.get = MagicMock(side_effect=mock_get)

        with patch("app.fetchers.hackernews.get", return_value=None):
            with patch("app.fetchers.hackernews.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 0  # Both are non-stories

    def test_fetch_item_error_handling(self, fetcher):
        """Test fetch handles individual item errors."""
        top_stories = [1001, 1002]

        def mock_get(url):
            if url == "/v0/topstories.json":
                return MagicMock(status_code=200, json=lambda: top_stories, headers={})
            elif "/v0/item/1001.json" in url:
                return MagicMock(
                    status_code=200,
                    json=lambda: {
                        "id": 1001,
                        "title": "Valid Story",
                        "url": "https://example.com",
                        "type": "story",
                    },
                    headers={},
                )
            elif "/v0/item/1002.json" in url:
                # Simulate network error
                raise Exception("Network error")
            return MagicMock(status_code=200, json=dict, headers={})

        fetcher.client.get = MagicMock(side_effect=mock_get)

        with patch("app.fetchers.hackernews.get", return_value=None):
            with patch("app.fetchers.hackernews.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1  # Only first item succeeded
        assert result.items[0]["title"] == "Valid Story"

    def test_fetch_topstories_error(self, fetcher):
        """Test fetch handles top stories API error."""
        fetcher.client.get = MagicMock(side_effect=Exception("API down"))

        with patch("app.fetchers.hackernews.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
        assert "API down" in result.error

    def test_fetch_empty_topstories(self, fetcher):
        """Test fetch handles empty top stories."""
        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=list, headers={}))

        with patch("app.fetchers.hackernews.get", return_value=None):
            with patch("app.fetchers.hackernews.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 0

    def test_fetch_respects_limit(self, fetcher):
        """Test fetch respects the configured limit."""
        # Create 20 story IDs
        top_stories = list(range(1001, 1021))

        def mock_get(url):
            if url == "/v0/topstories.json":
                return MagicMock(status_code=200, json=lambda: top_stories, headers={})
            item_id = int(url.split("/")[-1].replace(".json", ""))
            return MagicMock(
                status_code=200,
                json=lambda: {
                    "id": item_id,
                    "title": f"Story {item_id}",
                    "url": "https://example.com",
                    "type": "story",
                },
                headers={},
            )

        fetcher.client.get = MagicMock(side_effect=mock_get)

        with patch("app.fetchers.hackernews.get", return_value=None):
            with patch("app.fetchers.hackernews.set"):
                result = fetcher.fetch()

        # Should only fetch 15 items (default limit from config)
        assert len(result.items) == 15


class TestGitHubFetcher:
    """Tests for GitHubFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="github",
            enabled=True,
            rate_limit=30,
            rate_period=60.0,
            cache_ttl=1800,
            extra={"base_url": "https://api.github.com", "github_token": "test-token"},
        )
        from app.fetchers.github import GitHubFetcher

        return GitHubFetcher(config)

    def test_fetch_success(self, fetcher):
        """Test successful fetch of GitHub notifications."""
        notifications = [
            {
                "id": "notif-1",
                "subject": {
                    "title": "Issue #1",
                    "url": "https://api.github.com/repos/owner/repo/issues/1",
                },
                "repository": {"html_url": "https://github.com/owner/repo"},
            },
            {
                "id": "notif-2",
                "subject": {
                    "title": "PR #2",
                    "url": "https://api.github.com/repos/owner/repo/pulls/2",
                },
                "repository": {"html_url": "https://github.com/owner/repo"},
            },
        ]

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: notifications, headers={}))

        with patch("app.fetchers.github.get", return_value=None):
            with patch("app.fetchers.github.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 2

        assert result.items[0]["source"] == "github"
        assert result.items[0]["external_id"] == "notif-1"
        assert result.items[0]["title"] == "Issue #1"
        assert result.items[0]["url"] == "https://api.github.com/repos/owner/repo/issues/1"

        assert result.items[1]["title"] == "PR #2"
        assert result.items[1]["url"] == "https://api.github.com/repos/owner/repo/pulls/2"

    def test_fetch_cached(self, fetcher):
        """Test fetch returns cached data."""
        cached = [
            {
                "source": "github",
                "external_id": "1",
                "title": "Cached",
                "url": "https://example.com",
            }
        ]

        with patch("app.fetchers.github.get", return_value=cached):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.items == cached

    def test_fetch_no_token(self):
        """Test fetch is skipped when no token configured."""
        config = FetcherConfig(
            name="github",
            enabled=True,
            rate_limit=30,
            rate_period=60.0,
            cache_ttl=1800,
            extra={"base_url": "https://api.github.com", "github_token": ""},
        )
        from app.fetchers.github import GitHubFetcher

        fetcher = GitHubFetcher(config)

        with patch("app.fetchers.github.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 0
        fetcher.client.get.assert_not_called()

    def test_fetch_error_handling(self, fetcher):
        """Test fetch handles errors."""
        fetcher.client.get = MagicMock(side_effect=Exception("GitHub API error"))

        with patch("app.fetchers.github.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
        assert "GitHub API error" in result.error

    def test_fetch_invalid_response(self, fetcher):
        """Test fetch handles invalid response format."""
        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: "not a list", headers={}))

        with patch("app.fetchers.github.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 0

    def test_parse_notification_without_url(self, fetcher):
        """Test parsing notification without subject URL."""
        notifications = [
            {
                "id": "notif-1",
                "subject": {"title": "Issue without URL"},
                "repository": {"html_url": "https://github.com/owner/repo"},
            }
        ]

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: notifications, headers={}))

        with patch("app.fetchers.github.get", return_value=None):
            with patch("app.fetchers.github.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1
        assert result.items[0]["url"] == "https://github.com/owner/repo"  # Falls back to repo URL

    def test_parse_notification_missing_fields(self, fetcher):
        """Test parsing notification with missing fields."""
        notifications = [
            {"id": "notif-1"},  # Minimal notification
        ]

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: notifications, headers={}))

        with patch("app.fetchers.github.get", return_value=None):
            with patch("app.fetchers.github.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1
        assert result.items[0]["source"] == "github"
        assert result.items[0]["external_id"] == "notif-1"
        assert result.items[0]["title"] == "notif-1"  # Falls back to ID
        assert result.items[0]["url"] is None
