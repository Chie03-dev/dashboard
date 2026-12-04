from unittest.mock import MagicMock, patch

import pytest

from app.fetchers.base import FetcherConfig, FetchStatus
from app.fetchers.epic import EpicFetcher


class TestEpicFetcher:
    """Tests for EpicFetcher."""

    @pytest.fixture
    def fetcher(self):
        config = FetcherConfig(
            name="epic",
            enabled=True,
            rate_limit=10,
            rate_period=60.0,
            cache_ttl=1800,
            extra={"base_url": "https://store-site-backend-static.ak.epicgames.com"},
        )
        return EpicFetcher(config)

    @pytest.fixture
    def sample_response(self):
        return {
            "data": {
                "Catalog": {
                    "searchStore": {
                        "elements": [
                            {
                                "id": "epic-123",
                                "title": "Epic Free Game",
                                "price": {"totalPrice": {"discountPrice": 0}},
                                "promotions": {
                                    "promotionalOffers": [
                                        {
                                            "promotionalOffers": [
                                                {
                                                    "discountSetting": {"discountPercentage": 100},
                                                    "endDate": "2025-12-31T23:59:59.000Z",
                                                }
                                            ]
                                        }
                                    ]
                                },
                                "keyImages": [
                                    {
                                        "type": "Thumbnail",
                                        "url": "https://epic.com/thumb.jpg",
                                    }
                                ],
                                "offerType": "BASE_GAME",
                                "catalogNs": {"mappings": [{"pageSlug": "epic-free-game"}]},
                            }
                        ]
                    }
                }
            }
        }

    def test_parse_free_game(self, fetcher, sample_response):
        """Test parsing a free game from Epic."""
        sample_response["data"]["Catalog"]["searchStore"]["elements"][0]

        # Access the internal parsing method through fetch
        with patch("app.fetchers.epic.get", return_value=None):
            with patch("app.fetchers.epic.set"):
                fetcher.client.get = MagicMock(
                    return_value=MagicMock(
                        status_code=200,
                        json=MagicMock(return_value=sample_response),
                        headers={},
                    )
                )
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1
        item = result.items[0]
        assert item["source"] == "epic"
        assert item["external_id"] == "epic-123"
        assert item["title"] == "Epic Free Game"
        assert item["platform"] == "PC (Epic)"
        assert item["url"] == "https://store.epicgames.com/en-US/p/epic-free-game"
        assert item["thumbnail"] == "https://epic.com/thumb.jpg"
        assert item["category"] == "Game"

    def test_parse_dlc(self, fetcher):
        """Test parsing DLC from Epic."""
        response = {
            "data": {
                "Catalog": {
                    "searchStore": {
                        "elements": [
                            {
                                "id": "epic-dlc-1",
                                "title": "Free DLC",
                                "price": {"totalPrice": {"discountPrice": 0}},
                                "promotions": {
                                    "promotionalOffers": [
                                        {
                                            "promotionalOffers": [
                                                {
                                                    "discountSetting": {"discountPercentage": 100},
                                                    "endDate": "2025-12-31T23:59:59.000Z",
                                                }
                                            ]
                                        }
                                    ]
                                },
                                "keyImages": [
                                    {
                                        "type": "Thumbnail",
                                        "url": "https://epic.com/dlcthumb.jpg",
                                    }
                                ],
                                "offerType": "ADD_ON",
                                "catalogNs": {"mappings": [{"pageSlug": "free-dlc"}]},
                            }
                        ]
                    }
                }
            }
        }

        with patch("app.fetchers.epic.get", return_value=None):
            with patch("app.fetchers.epic.set"):
                fetcher.client.get = MagicMock(
                    return_value=MagicMock(
                        status_code=200,
                        json=MagicMock(return_value=response),
                        headers={},
                    )
                )
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1
        assert result.items[0]["category"] == "DLC"
        assert result.items[0]["url"] == "https://store.epicgames.com/en-US/p/free-dlc"

    def test_parse_bundle(self, fetcher):
        """Test parsing bundle from Epic."""
        response = {
            "data": {
                "Catalog": {
                    "searchStore": {
                        "elements": [
                            {
                                "id": "epic-bundle-1",
                                "title": "Free Bundle",
                                "price": {"totalPrice": {"discountPrice": 0}},
                                "promotions": {
                                    "promotionalOffers": [
                                        {
                                            "promotionalOffers": [
                                                {
                                                    "discountSetting": {"discountPercentage": 100},
                                                    "endDate": "2025-12-31T23:59:59.000Z",
                                                }
                                            ]
                                        }
                                    ]
                                },
                                "keyImages": [
                                    {
                                        "type": "Thumbnail",
                                        "url": "https://epic.com/bundlethumb.jpg",
                                    }
                                ],
                                "offerType": "BUNDLE",
                                "catalogNs": {"mappings": [{"pageSlug": "free-bundle"}]},
                            }
                        ]
                    }
                }
            }
        }

        with patch("app.fetchers.epic.get", return_value=None):
            with patch("app.fetchers.epic.set"):
                fetcher.client.get = MagicMock(
                    return_value=MagicMock(
                        status_code=200,
                        json=MagicMock(return_value=response),
                        headers={},
                    )
                )
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert result.items[0]["category"] == "Bundle"

    def test_parse_price_zero_no_promo(self, fetcher):
        """Test game with price 0 but no promotion."""
        response = {
            "data": {
                "Catalog": {
                    "searchStore": {
                        "elements": [
                            {
                                "id": "epic-free-1",
                                "title": "Always Free Game",
                                "price": {"totalPrice": {"discountPrice": 0}},
                                "promotions": None,
                                "keyImages": [
                                    {
                                        "type": "Thumbnail",
                                        "url": "https://epic.com/freethumb.jpg",
                                    }
                                ],
                                "offerType": "BASE_GAME",
                                "catalogNs": {"mappings": [{"pageSlug": "always-free"}]},
                            }
                        ]
                    }
                }
            }
        }

        with patch("app.fetchers.epic.get", return_value=None):
            with patch("app.fetchers.epic.set"):
                fetcher.client.get = MagicMock(
                    return_value=MagicMock(
                        status_code=200,
                        json=MagicMock(return_value=response),
                        headers={},
                    )
                )
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 1
        assert result.items[0]["title"] == "Always Free Game"

    def test_skip_paid_game(self, fetcher):
        """Test that paid games are skipped."""
        response = {
            "data": {
                "Catalog": {
                    "searchStore": {
                        "elements": [
                            {
                                "id": "epic-paid-1",
                                "title": "Paid Game",
                                "price": {"totalPrice": {"discountPrice": 2999}},
                                "promotions": {
                                    "promotionalOffers": [
                                        {
                                            "promotionalOffers": [
                                                {
                                                    "discountSetting": {"discountPercentage": 50},
                                                    "endDate": "2025-12-31T23:59:59.000Z",
                                                }
                                            ]
                                        }
                                    ]
                                },
                                "keyImages": [],
                                "offerType": "BASE_GAME",
                                "catalogNs": {"mappings": [{"pageSlug": "paid-game"}]},
                            }
                        ]
                    }
                }
            }
        }

        with patch("app.fetchers.epic.get", return_value=None):
            with patch("app.fetchers.epic.set"):
                fetcher.client.get = MagicMock(
                    return_value=MagicMock(
                        status_code=200,
                        json=MagicMock(return_value=response),
                        headers={},
                    )
                )
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 0

    def test_cached_response(self, fetcher, sample_response):
        """Test fetch returns cached data."""
        with patch(
            "app.fetchers.epic.get",
            return_value=sample_response["data"]["Catalog"]["searchStore"]["elements"],
        ):
            result = fetcher.fetch()

        assert result.status == FetchStatus.CACHED
        assert result.cached is True

    def test_fetch_error_handling(self, fetcher):
        """Test fetch handles errors gracefully."""
        fetcher.client.get = MagicMock(side_effect=Exception("API error"))

        with patch("app.fetchers.epic.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.FAILED
        assert "API error" in result.error

    def test_fetch_invalid_response(self, fetcher):
        """Test fetch handles invalid response structure."""
        fetcher.client.get = MagicMock(
            return_value=MagicMock(
                status_code=200,
                json=MagicMock(return_value={"invalid": "structure"}),
                headers={},
            )
        )

        with patch("app.fetchers.epic.get", return_value=None):
            result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert len(result.items) == 0

    def test_slug_extraction_priority(self, fetcher):
        """Test slug extraction priority: catalogNs > offerMappings."""
        # Test catalogNs mapping
        element1 = {
            "id": "test-1",
            "title": "Test 1",
            "price": {"totalPrice": {"discountPrice": 0}},
            "promotions": {"promotionalOffers": []},
            "keyImages": [],
            "offerType": "BASE_GAME",
            "catalogNs": {"mappings": [{"pageSlug": "from-catalogns"}]},
            "offerMappings": [{"pageSlug": "from-offermappings"}],
        }

        # Test offerMappings fallback
        element2 = {
            "id": "test-2",
            "title": "Test 2",
            "price": {"totalPrice": {"discountPrice": 0}},
            "promotions": {"promotionalOffers": []},
            "keyImages": [],
            "offerType": "BASE_GAME",
            "offerMappings": [{"pageSlug": "from-offermappings-only"}],
        }

        from app.fetchers.epic import _epic_slug

        assert _epic_slug(element1) == "from-catalogns"
        assert _epic_slug(element2) == "from-offermappings-only"

    def test_promo_flattening(self, fetcher):
        """Test promotional offer flattening."""
        from app.fetchers.epic import _flatten_promos

        groups = [
            {"promotionalOffers": [{"id": 1}, {"id": 2}]},
            {"promotionalOffers": [{"id": 3}]},
            {},  # No promotionalOffers
            {"promotionalOffers": []},  # Empty
        ]

        result = _flatten_promos(groups)
        assert len(result) == 3
        assert result[0]["id"] == 1
        assert result[1]["id"] == 2
        assert result[2]["id"] == 3

    def test_end_date_extraction(self, fetcher):
        """Test end date extraction from various sources."""
        # Test from current promotional offers
        element = {
            "id": "test-1",
            "title": "Test",
            "price": {"totalPrice": {"discountPrice": 0}},
            "promotions": {
                "promotionalOffers": [
                    {
                        "promotionalOffers": [
                            {
                                "discountSetting": {"discountPercentage": 100},
                                "endDate": "2025-12-31T23:59:59.000Z",
                            },
                        ]
                    }
                ]
            },
            "keyImages": [],
            "offerType": "BASE_GAME",
            "catalogNs": {"mappings": [{"pageSlug": "test"}]},
        }

        with patch("app.fetchers.epic.get", return_value=None):
            with patch("app.fetchers.epic.set"):
                fetcher.client.get = MagicMock(
                    return_value=MagicMock(
                        status_code=200,
                        json=MagicMock(return_value={"data": {"Catalog": {"searchStore": {"elements": [element]}}}}),
                        headers={},
                    )
                )
                result = fetcher.fetch()

        assert result.status == FetchStatus.SUCCESS
        assert result.items[0]["end_date"] == "2025-12-31T23:59:59+00:00"
