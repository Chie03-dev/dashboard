import pytest
from unittest.mock import MagicMock, patch

from app.fetchers.itchio import ItchioFetcher
from app.fetchers.humblebundle import HumbleBundleFetcher
from app.fetchers.base import FetcherConfig, FetchResult, FetchStatus


class TestItchioFetcher:
    """Tests for ItchioFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="itchio",
            enabled=True,
            rate_limit=10,
            rate_period=60.0,
            cache_ttl=3600,
            extra={"base_url": "https://itch.io"},
        )
        return ItchioFetcher(config)

    def test_fetch_success(self, fetcher):
        """Test successful fetch of Itch.io free games."""
        response = [
            {
                "title": "Free Itch Game",
                "url": "https://itch.io/game/free-game",
                "cover_url": "https://itch.io/cover.jpg",
                "platforms": ["windows", "linux"],
                "short_text": "A free game",
                "published_at": "2025-01-15T00:00:00Z",
            },
            {
                "title": "Another Free Game",
                "url": "https://itch.io/game/another-game",
                "cover_url": "https://itch.io/cover2.jpg",
                "platforms": ["web"],
                "short_text": "Another free game",
                "published_at": "2025-01-10T00:00:00Z",
            },
        ]

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: response, headers={}))

        with patch("app.fetchers.itchio.get", return_value=None):
            with patch("app.fetchers.itchio.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 2

        assert result.items[0]["title"] == "Free Itch Game"
        assert result.items[0]["url"] == "https://itch.io/game/free-game"
        assert result.items[0]["platform"] == "windows, linux"

    def test_fetch_cached(self, fetcher):
        """Test fetch returns cached data."""
        cached = [{"title": "Cached Game", "url": "https://itch.io/game"}]

        with patch("app.fetchers.itchio.get", return_value=cached):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.items == cached
        assert result.cached is True

    def test_fetch_error(self, fetcher):
        """Test fetch handles errors."""
        fetcher.client.get = MagicMock(side_effect=Exception("API error"))

        with patch("app.fetchers.itchio.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
        assert "API error" in result.error


class TestHumbleBundleFetcher:
    """Tests for HumbleBundleFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="humblebundle",
            enabled=True,
            rate_limit=10,
            rate_period=60.0,
            cache_ttl=3600,
            extra={"base_url": "https://www.humblebundle.com"},
        )
        return HumbleBundleFetcher(config)

    def test_fetch_success(self, fetcher):
        """Test successful fetch of Humble Bundle free games."""
        response = {
            "choices": [
                {
                    "id": "choice-1",
                    "product": {
                        "human_name": "Free Humble Game",
                        "cover": {"url": "https://humblebundle.com/cover.jpg"},
                        "platforms": ["windows", "mac", "linux"],
                        "description": "A free game from Humble Bundle",
                    },
                    "price": {"amount": 0, "original": {"amount": 19.99}},
                    "is_free": True,
                },
                {
                    "id": "choice-2",
                    "product": {
                        "human_name": "Paid Humble Game",
                        "cover": {"url": "https://humblebundle.com/cover2.jpg"},
                        "platforms": ["windows"],
                        "description": "A paid game",
                    },
                    "price": {"amount": 9.99, "original": {"amount": 19.99}},
                    "is_free": False,
                },
            ],
        }

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: response, headers={}))

        with patch("app.fetchers.humblebundle.get", return_value=None):
            with patch("app.fetchers.humblebundle.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1  # Only free game

        assert result.items[0]["title"] == "Free Humble Game"
        assert result.items[0]["url"] == "https://www.humblebundle.com/subscription/choices?choice=choice-1"
        assert result.items[0]["platform"] == "windows, mac, linux"

    def test_fetch_cached(self, fetcher):
        """Test fetch returns cached data."""
        cached = [{"title": "Cached Game", "url": "https://humblebundle.com"}]

        with patch("app.fetchers.humblebundle.get", return_value=cached):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.items == cached

    def test_fetch_error(self, fetcher):
        """Test fetch handles errors."""
        fetcher.client.get = MagicMock(side_effect=Exception("API error"))

        with patch("app.fetchers.humblebundle.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
        assert "API error" in result.error
