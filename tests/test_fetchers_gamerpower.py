from unittest.mock import MagicMock, patch

import pytest

from app.fetchers.base import FetcherConfig, FetchStatus
from app.fetchers.gamerpower import GamerPowerFetcher


class TestGamerPowerFetcher:
    """Tests for GamerPowerFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="gamerpower",
            enabled=True,
            rate_limit=10,
            rate_period=60.0,
            cache_ttl=1800,
            extra={"base_url": "https://www.gamerpower.com"},
        )
        return GamerPowerFetcher(config)

    @pytest.fixture
    def sample_response(self):
        return [
            {
                "id": 12345,
                "title": "Test Game",
                "type": "Game",
                "platforms": "PC",
                "open_giveaway_url": "https://gamerpower.com/game/12345",
                "thumbnail": "https://example.com/thumb.jpg",
                "end_date": "2025-12-31 23:59:59",
            },
            {
                "id": 12346,
                "title": "Another Game",
                "type": "DLC",
                "platforms": "PC, PS5",
                "open_giveaway_url": "https://gamerpower.com/game/12346",
                "thumbnail": "https://example.com/thumb2.jpg",
                "end_date": "2026-01-15 23:59:59",
            },
        ]

    def test_parse_item(self, fetcher, sample_response):
        """Test parsing a single item."""
        item = sample_response[0]
        parsed = fetcher.parse_item(item)

        assert parsed is not None
        assert parsed["source"] == "gamerpower"
        assert parsed["external_id"] == "12345"
        assert parsed["title"] == "Test Game"
        assert parsed["platform"] == "PC"
        assert parsed["url"] == "https://gamerpower.com/game/12345"
        assert parsed["thumbnail"] == "https://example.com/thumb.jpg"
        assert parsed["category"] == "Game"
        assert parsed["end_date"] == "2025-12-31T23:59:59+00:00"

    def test_parse_item_with_gamerpower_url_fallback(self, fetcher):
        """Test parsing when open_giveaway_url is missing."""
        item = {
            "id": 12347,
            "title": "Fallback Game",
            "type": "Game",
            "platforms": "PC",
            "gamerpower_url": "https://gamerpower.com/game/12347",
            "thumbnail": "https://example.com/thumb3.jpg",
            "end_date": "2025-12-31 23:59:59",
        }
        parsed = fetcher.parse_item(item)

        assert parsed["url"] == "https://gamerpower.com/game/12347"

    def test_parse_item_with_image_fallback(self, fetcher):
        """Test parsing when thumbnail is missing but image exists."""
        item = {
            "id": 12348,
            "title": "Image Fallback",
            "type": "Game",
            "platforms": "PC",
            "open_giveaway_url": "https://gamerpower.com/game/12348",
            "image": "https://example.com/image.jpg",
            "end_date": "2025-12-31 23:59:59",
        }
        parsed = fetcher.parse_item(item)

        assert parsed["thumbnail"] == "https://example.com/image.jpg"

    def test_parse_item_invalid_type(self, fetcher):
        """Test parsing non-game items (should still parse)."""
        item = {
            "id": 12349,
            "title": "Not a Game",
            "type": "Beta",
            "platforms": "PC",
            "open_giveaway_url": "https://gamerpower.com/game/12349",
            "end_date": "2025-12-31 23:59:59",
        }
        parsed = fetcher.parse_item(item)

        assert parsed is not None
        assert parsed["category"] == "Beta"

    def test_parse_item_missing_fields(self, fetcher):
        """Test parsing with missing optional fields."""
        item = {
            "id": 12350,
            "title": "Minimal Game",
        }
        parsed = fetcher.parse_item(item)

        assert parsed is not None
        assert parsed["source"] == "gamerpower"
        assert parsed["external_id"] == "12350"
        assert parsed["title"] == "Minimal Game"
        assert parsed["platform"] == ""
        assert parsed["url"] is None
        assert parsed["thumbnail"] is None
        assert parsed["category"] == "Game"  # Defaults to "Game" when missing
        assert parsed["end_date"] is None

    def test_parse_item_invalid_input(self, fetcher):
        """Test parsing invalid input."""
        assert fetcher.parse_item(None) is None
        assert fetcher.parse_item("not a dict") is None
        assert fetcher.parse_item(123) is None
        assert fetcher.parse_item([]) is None

    def test_fetch_success(self, fetcher, sample_response, mock_response):
        """Test successful fetch."""
        mock_response_obj = mock_response(json_data=sample_response, status_code=200)
        fetcher.client.get = MagicMock(return_value=mock_response_obj)

        # Mock cache to return None (cache miss)
        with patch("app.fetchers.gamerpower.get", return_value=None):
            with patch("app.fetchers.gamerpower.set") as mock_set:
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 2
        assert result.items[0]["title"] == "Test Game"
        assert result.items[1]["title"] == "Another Game"
        assert result.duration_ms > 0
        mock_set.assert_called_once()

    def test_fetch_cached(self, fetcher, sample_response):
        """Test fetch returns cached data."""
        with patch("app.fetchers.gamerpower.get", return_value=sample_response):
            # Need to mock client.get to verify it's not called
            fetcher.client.get = MagicMock()
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.items == sample_response
        assert result.cached is True
        fetcher.client.get.assert_not_called()

    def test_fetch_304_not_modified(self, fetcher, mock_response):
        """Test fetch handles 304 Not Modified."""
        mock_response_obj = mock_response(status_code=304)
        fetcher.client.get = MagicMock(return_value=mock_response_obj)

        with patch("app.fetchers.gamerpower.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.SKIPPED
        assert result.items == []

    def test_fetch_invalid_response_format(self, fetcher, mock_response):
        """Test fetch handles invalid response format."""
        mock_response_obj = mock_response(json_data={"not": "a list"}, status_code=200)
        fetcher.client.get = MagicMock(return_value=mock_response_obj)

        with patch("app.fetchers.gamerpower.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
        assert result.error == "Invalid response format"

    def test_fetch_network_error(self, fetcher):
        """Test fetch handles network errors."""
        fetcher.client.get = MagicMock(side_effect=Exception("Network error"))

        with patch("app.fetchers.gamerpower.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
        assert "Network error" in result.error

    def test_parse_gp_date_valid(self):
        """Test date parsing with valid formats."""
        from app.fetchers.gamerpower import _parse_gp_date

        assert _parse_gp_date("2025-12-31 23:59:59") == "2025-12-31T23:59:59+00:00"
        # fromisoformat without timezone returns naive datetime, isoformat doesn't add +00:00
        assert _parse_gp_date("2025-12-31T23:59:59") == "2025-12-31T23:59:59"
        assert _parse_gp_date("2025-12-31T23:59:59Z") == "2025-12-31T23:59:59+00:00"
        assert _parse_gp_date("2025-12-31T23:59:59+00:00") == "2025-12-31T23:59:59+00:00"

    def test_parse_gp_date_invalid(self):
        """Test date parsing with invalid/empty inputs."""
        from app.fetchers.gamerpower import _parse_gp_date

        assert _parse_gp_date("") is None
        assert _parse_gp_date("N/A") is None
        assert _parse_gp_date(None) is None
        assert _parse_gp_date("invalid-date") is None
