from unittest.mock import MagicMock, patch

import pytest

from app.fetchers.base import FetcherConfig, FetchStatus
from app.fetchers.cheapshark import CheapSharkFetcher
from app.fetchers.gog import GOGFetcher
from app.fetchers.openmeteo import OpenMeteoFetcher
from app.fetchers.reddit import RedditFetcher
from app.fetchers.steam import SteamFetcher


class TestCheapSharkFetcher:
    """Tests for CheapSharkFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="cheapshark",
            enabled=True,
            rate_limit=10,
            rate_period=60.0,
            cache_ttl=3600,
            extra={"base_url": "https://www.cheapshark.com", "limit": 12},
        )
        return CheapSharkFetcher(config)

    def test_fetch_success(self, fetcher):
        """Test successful fetch of CheapShark deals."""
        response = [
            {
                "gameID": "12345",
                "title": "Cheap Game",
                "storeID": "1",
                "dealID": "deal-123",
                "normalPrice": "29.99",
                "salePrice": "0.00",
                "thumb": "https://example.com/thumb.jpg",
                "steamAppID": "12345",
                "metacriticScore": 85,
            },
            {
                "gameID": "12346",
                "title": "Another Deal",
                "storeID": "1",
                "dealID": "deal-124",
                "normalPrice": "19.99",
                "salePrice": "9.99",
                "thumb": "https://example.com/thumb2.jpg",
            },
        ]

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: response, headers={}))

        with patch("app.fetchers.cheapshark.get", return_value=None):
            with patch("app.fetchers.cheapshark.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 2

        # Only free games (salePrice == 0) should be included
        assert result.items[0]["title"] == "Cheap Game"
        assert result.items[0]["external_id"] == "12345"
        assert result.items[0]["url"] == "https://www.cheapshark.com/redirect?dealID=deal-123"

    def test_fetch_only_free_games(self, fetcher):
        """Test that only free games (salePrice == 0) are included."""
        response = [
            {
                "gameID": "1",
                "title": "Free Game",
                "salePrice": "0.00",
                "dealID": "d1",
                "thumb": "",
            },
            {
                "gameID": "2",
                "title": "Paid Game",
                "salePrice": "9.99",
                "dealID": "d2",
                "thumb": "",
            },
            {
                "gameID": "3",
                "title": "Also Free",
                "salePrice": "0",
                "dealID": "d3",
                "thumb": "",
            },
        ]

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: response, headers={}))

        with patch("app.fetchers.cheapshark.get", return_value=None):
            with patch("app.fetchers.cheapshark.set"):
                result = fetcher.fetch()

        assert len(result.items) == 2
        titles = [item["title"] for item in result.items]
        assert "Free Game" in titles
        assert "Also Free" in titles
        assert "Paid Game" not in titles

    def test_fetch_cached(self, fetcher):
        """Test fetch returns cached data."""
        cached = [
            {
                "source": "cheapshark",
                "external_id": "1",
                "title": "Cached",
                "url": "https://example.com",
            }
        ]

        with patch("app.fetchers.cheapshark.get", return_value=cached):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.items == cached

    def test_fetch_error(self, fetcher):
        """Test fetch handles errors."""
        fetcher.client.get = MagicMock(side_effect=Exception("API error"))

        with patch("app.fetchers.cheapshark.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
        assert "API error" in result.error


class TestOpenMeteoFetcher:
    """Tests for OpenMeteoFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="openmeteo",
            enabled=True,
            rate_limit=60,
            rate_period=60.0,
            cache_ttl=600,
            extra={
                "base_url": "https://api.open-meteo.com",
                "latitude": 40.7128,
                "longitude": -74.0060,
            },
        )
        return OpenMeteoFetcher(config)

    def test_fetch_success(self, fetcher):
        """Test successful fetch of weather data."""
        response = {
            "current_weather": {
                "temperature": 22.5,
                "windspeed": 10.2,
                "winddirection": 180,
                "weathercode": 0,
                "time": "2025-01-15T12:00",
            }
        }

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: response, headers={}))

        with patch("app.fetchers.openmeteo.get", return_value=None):
            with patch("app.fetchers.openmeteo.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1
        item = result.items[0]
        assert item["source"] == "openmeteo"
        assert item["external_id"] == "current"
        assert item["title"] == "Current Weather"
        assert "22.5°C" in item["title"]
        assert "temperature" in item
        assert item["temperature"] == 22.5

    def test_fetch_cached(self, fetcher):
        """Test fetch returns cached data."""
        cached = [{"source": "openmeteo", "external_id": "current", "title": "Cached Weather"}]

        with patch("app.fetchers.openmeteo.get", return_value=cached):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.items == cached

    def test_fetch_error(self, fetcher):
        """Test fetch handles errors."""
        fetcher.client.get = MagicMock(side_effect=Exception("Weather API error"))

        with patch("app.fetchers.openmeteo.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
        assert "Weather API error" in result.error


class TestSteamFetcher:
    """Tests for SteamFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="steam",
            enabled=True,
            rate_limit=20,
            rate_period=60.0,
            cache_ttl=3600,
            extra={"base_url": "https://store.steampowered.com"},
        )
        return SteamFetcher(config)

    def test_fetch_success(self, fetcher):
        """Test successful fetch of Steam free games."""
        response = {
            "data": {
                "results": [
                    {
                        "id": 12345,
                        "name": "Free Steam Game",
                        "header_image": "https://steam.com/header.jpg",
                        "platforms": {"windows": True, "mac": False, "linux": True},
                        "release_date": {"coming_soon": False, "date": "15 Jan, 2025"},
                        "price_overview": {"final": 0, "currency": "USD"},
                    }
                ]
            }
        }

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: response, headers={}))

        with patch("app.fetchers.steam.get", return_value=None):
            with patch("app.fetchers.steam.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1
        item = result.items[0]
        assert item["source"] == "steam"
        assert item["external_id"] == "12345"
        assert item["title"] == "Free Steam Game"
        assert item["platform"] == "Windows, Linux"

    def test_fetch_cached(self, fetcher):
        """Test fetch returns cached data."""
        cached = [{"source": "steam", "external_id": "1", "title": "Cached Game"}]

        with patch("app.fetchers.steam.get", return_value=cached):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.items == cached

    def test_fetch_error(self, fetcher):
        """Test fetch handles errors."""
        fetcher.client.get = MagicMock(side_effect=Exception("Steam API error"))

        with patch("app.fetchers.steam.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED


class TestGOGFetcher:
    """Tests for GOGFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="gog",
            enabled=True,
            rate_limit=10,
            rate_period=60.0,
            cache_ttl=3600,
            extra={"base_url": "https://api.gog.com/v2"},
        )
        return GOGFetcher(config)

    def test_fetch_success(self, fetcher):
        """Test successful fetch of GOG free games."""
        response = {
            "products": [
                {
                    "id": "gog-123",
                    "title": "Free GOG Game",
                    "slug": "free-gog-game",
                    "price": {"amount": "0", "currency": "USD"},
                    "images": {"thumbnail": "https://gog.com/thumb.jpg"},
                }
            ]
        }

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: response, headers={}))

        with patch("app.fetchers.gog.get", return_value=None):
            with patch("app.fetchers.gog.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1
        item = result.items[0]
        assert item["source"] == "gog"
        assert item["external_id"] == "gog-123"
        assert item["title"] == "Free GOG Game"
        assert item["url"] == "https://www.gog.com/game/free-gog-game"

    def test_fetch_cached(self, fetcher):
        """Test fetch returns cached data."""
        cached = [{"source": "gog", "external_id": "1", "title": "Cached Game"}]

        with patch("app.fetchers.gog.get", return_value=cached):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED

    def test_fetch_error(self, fetcher):
        """Test fetch handles errors."""
        fetcher.client.get = MagicMock(side_effect=Exception("GOG API error"))

        with patch("app.fetchers.gog.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED


class TestRedditFetcher:
    """Tests for RedditFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="reddit",
            enabled=True,
            rate_limit=30,
            rate_period=60.0,
            cache_ttl=1800,
            extra={
                "base_url": "https://www.reddit.com",
                "subreddits": ["GameDealsFree", "FreeGameFindings", "Freeware"],
            },
        )
        return RedditFetcher(config)

    def test_fetch_success(self, fetcher):
        """Test successful fetch of Reddit posts."""
        response = {
            "data": {
                "children": [
                    {
                        "data": {
                            "id": "post1",
                            "title": "[Steam] Free Game Giveaway",
                            "url": "https://reddit.com/r/GameDealsFree/comments/post1",
                            "selftext": "",
                            "subreddit": "GameDealsFree",
                        }
                    },
                    {
                        "data": {
                            "id": "post2",
                            "title": "Another Free Game",
                            "url": "https://reddit.com/r/FreeGameFindings/comments/post2",
                            "selftext": "Description here",
                            "subreddit": "FreeGameFindings",
                        }
                    },
                ]
            }
        }

        fetcher.client.get = MagicMock(return_value=MagicMock(status_code=200, json=lambda: response, headers={}))

        with patch("app.fetchers.reddit.get", return_value=None):
            with patch("app.fetchers.reddit.set"):
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 2

        assert result.items[0]["source"] == "reddit"
        assert result.items[0]["external_id"] == "post1"
        assert result.items[0]["title"] == "[Steam] Free Game Giveaway"
        assert result.items[0]["url"] == "https://reddit.com/r/GameDealsFree/comments/post1"

    def test_fetch_cached(self, fetcher):
        """Test fetch returns cached data."""
        cached = [{"source": "reddit", "external_id": "1", "title": "Cached Post"}]

        with patch("app.fetchers.reddit.get", return_value=cached):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.items == cached

    def test_fetch_error(self, fetcher):
        """Test fetch handles errors."""
        fetcher.client.get = MagicMock(side_effect=Exception("Reddit API error"))

        with patch("app.fetchers.reddit.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
