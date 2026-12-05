import os
import sys
from collections.abc import AsyncGenerator
from unittest.mock import MagicMock, patch

# Set webhook secrets BEFORE any app imports
os.environ["GITHUB_WEBHOOK_SECRET"] = "test-github-webhook-secret"
os.environ["EPIC_WEBHOOK_SECRET"] = "test-epic-webhook-secret"

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def setup_env():
    """Set up test environment variables."""
    os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-testing-only"
    os.environ["DATABASE_URL"] = ""
    os.environ["REDIS_URL"] = ""
    os.environ["GITHUB_TOKEN"] = "test-github-token"
    os.environ["LLM_API_KEY"] = "test-llm-key"
    os.environ["LLM_BASE_URL"] = "http://localhost:3001/v1"
    os.environ["GITHUB_WEBHOOK_SECRET"] = "test-github-webhook-secret"
    os.environ["EPIC_WEBHOOK_SECRET"] = "test-epic-webhook-secret"
    yield
    # Cleanup not needed as we're just setting env vars


@pytest.fixture
def mock_redis():
    """Mock Redis cache operations."""
    with patch("app.cache._redis_client", None):
        with patch("app.cache._redis_available", False):
            with patch("app.cache.get") as mock_get:
                with patch("app.cache.set") as mock_set:
                    with patch("app.cache.delete") as mock_delete:
                        with patch("app.cache.is_available", return_value=False):
                            yield {
                                "get": mock_get,
                                "set": mock_set,
                                "delete": mock_delete,
                            }


@pytest.fixture
def mock_db():
    """Mock database connection."""
    with patch("app.db.get_conn") as mock_get_conn:
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = MagicMock()
        mock_cursor.fetchone.return_value.__getitem__.side_effect = lambda k: "default-id"
        mock_cursor.fetchall.return_value = []
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.execute.return_value = mock_cursor
        mock_conn.commit = MagicMock()
        mock_conn.close = MagicMock()
        mock_conn.__enter__ = MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = MagicMock(return_value=None)
        mock_get_conn.return_value = mock_conn
        yield mock_conn


@pytest.fixture
def sample_gamerpower_response():
    """Sample GamerPower API response."""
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
            "platforms": "PC",
            "open_giveaway_url": "https://gamerpower.com/game/12346",
            "thumbnail": "https://example.com/thumb2.jpg",
            "end_date": "2026-01-15 23:59:59",
        },
    ]


@pytest.fixture
def sample_epic_response():
    """Sample Epic Games API response."""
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


@pytest.fixture
def sample_hn_response():
    """Sample HackerNews API response."""
    return [12345, 12346, 12347]


@pytest.fixture
def sample_hn_item_response():
    """Sample HackerNews item response."""
    return {
        "id": 12345,
        "title": "HN Story Title",
        "url": "https://example.com/story",
        "type": "story",
    }


@pytest.fixture
def sample_github_notification():
    """Sample GitHub notification response."""
    return [
        {
            "id": "notif-123",
            "subject": {
                "title": "Test Issue",
                "url": "https://api.github.com/repos/owner/repo/issues/1",
            },
            "repository": {"html_url": "https://github.com/owner/repo"},
        }
    ]


@pytest.fixture
def app():
    """Create FastAPI test app."""
    from app.main import app as fastapi_app

    return fastapi_app


@pytest.fixture
def client(app):
    """Create test client."""
    return TestClient(app)


@pytest.fixture
async def async_client(app) -> AsyncGenerator[AsyncClient, None]:
    """Create async test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
def auth_headers():
    """Create auth headers for testing."""
    from app.auth import create_token_pair

    tokens = create_token_pair(
        user_id="test-user-id",
        tenant_id="test-tenant-id",
        email="test@example.com",
        role="admin",
    )
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
def mock_http_client():
    """Mock HTTP client for fetchers."""
    with patch("app.http_clients.RateLimitedClient") as mock_client_class:
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        yield mock_client


@pytest.fixture
def mock_fetcher_registry():
    """Mock fetcher registry."""
    with patch("app.fetchers.fetcher_registry") as mock_registry:
        yield mock_registry


@pytest.fixture
def mock_celery():
    """Mock Celery tasks."""
    with patch("app.tasks.sync_games_task") as mock_sync_games:
        with patch("app.tasks.sync_dev_task") as mock_sync_dev:
            with patch("app.tasks.build_digest_task") as mock_build_digest:
                with patch("app.tasks.run_full_sync") as mock_full_sync:
                    yield {
                        "sync_games": mock_sync_games,
                        "sync_dev": mock_sync_dev,
                        "build_digest": mock_build_digest,
                        "full_sync": mock_full_sync,
                    }


@pytest.fixture(autouse=True)
def reset_modules():
    """Reset module-level state between tests."""
    # Reset fetcher registry
    from app.fetchers import fetcher_registry

    fetcher_registry._fetchers.clear()
    fetcher_registry._configs.clear()

    # Reset dead letter queue
    from app.fetchers.base import dead_letter_queue

    dead_letter_queue.clear()

    yield

    # Cleanup after test
    fetcher_registry._fetchers.clear()
    fetcher_registry._configs.clear()
    dead_letter_queue.clear()


class MockResponse:
    """Mock HTTP response."""

    def __init__(self, json_data=None, status_code=200, headers=None):
        self._json = json_data
        self.status_code = status_code
        self.headers = headers or {}

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")


@pytest.fixture
def mock_response():
    """Factory for creating mock responses."""

    def _create(json_data=None, status_code=200, headers=None):
        return MockResponse(json_data, status_code, headers)

    return _create
