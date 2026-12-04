import hashlib
import hmac
import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


def generate_github_signature(payload: dict, secret: str = "test-github-webhook-secret") -> tuple[str, bytes]:
    """Generate GitHub webhook signature and body bytes."""
    body = json.dumps(payload, separators=(",", ":")).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={signature}", body


def generate_epic_signature(payload: dict, secret: str = "test-epic-webhook-secret") -> tuple[str, bytes]:
    """Generate Epic webhook signature and body bytes."""
    body = json.dumps(payload, separators=(",", ":")).encode()
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(), body


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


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


class TestHealthAndMetrics:
    """Tests for health check and metrics endpoints."""

    def test_healthz(self, client, mock_db, mock_redis):
        """Test health check endpoint."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = (1,)
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/healthz")

        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "checks" in data
        assert "database" in data["checks"]
        assert "redis" in data["checks"]

    def test_metrics(self, client):
        """Test Prometheus metrics endpoint."""
        response = client.get("/metrics")

        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]


class TestGamesRoutes:
    """Tests for games API routes."""

    def test_list_games(self, client, mock_db, mock_redis, auth_headers):
        """Test listing games."""
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [
            {
                "id": 1,
                "tenant_id": "test-tenant-id",
                "source": "gamerpower",
                "external_id": "1",
                "title": "Game 1",
                "platform": "PC",
                "url": "https://test.com",
                "thumbnail": "https://test.com/thumb.jpg",
                "category": "Game",
                "end_date": "2025-12-31T23:59:59+00:00",
                "created_at": "2025-01-01T00:00:00+00:00",
            },
        ]
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/games", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["title"] == "Game 1"

    def test_list_games_pagination(self, client, mock_db, mock_redis, auth_headers):
        """Test games pagination."""
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/games?limit=10&offset=20", headers=auth_headers)

        assert response.status_code == 200

    def test_get_game(self, client, mock_db, mock_redis, auth_headers):
        """Test getting a specific game."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = {
            "id": 1,
            "tenant_id": "test-tenant-id",
            "source": "gamerpower",
            "external_id": "1",
            "title": "Game 1",
            "platform": "PC",
            "url": "https://test.com",
            "thumbnail": "https://test.com/thumb.jpg",
            "category": "Game",
            "end_date": "2025-12-31T23:59:59+00:00",
            "created_at": "2025-01-01T00:00:00+00:00",
        }
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/games/1", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "Game 1"

    def test_get_game_not_found(self, client, mock_db, mock_redis, auth_headers):
        """Test getting non-existent game."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = None
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/games/999", headers=auth_headers)

        assert response.status_code == 404

    def test_sync_games(self, client, mock_db, mock_redis, auth_headers):
        """Test triggering games sync."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = None
        mock_cursor.fetchall.return_value = []
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        with patch("app.routes.games.sync_games_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id="task-123")

            response = client.post("/api/games/sync", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "queued"
        assert data["task_id"] == "task-123"


class TestDevRoutes:
    """Tests for dev feed API routes."""

    def test_list_dev_items(self, client, mock_db, mock_redis, auth_headers):
        """Test listing dev items."""
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [
            {
                "id": 1,
                "tenant_id": "test-tenant-id",
                "source": "hackernews",
                "external_id": "1",
                "title": "HN Story",
                "url": "https://example.com",
                "fetched_at": "2025-01-01T00:00:00+00:00",
            },
        ]
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/dev", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["title"] == "HN Story"

    def test_get_dev_item(self, client, mock_db, mock_redis, auth_headers):
        """Test getting a specific dev item."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = {
            "id": 1,
            "tenant_id": "test-tenant-id",
            "source": "hackernews",
            "external_id": "1",
            "title": "HN Story",
            "url": "https://example.com",
            "fetched_at": "2025-01-01T00:00:00+00:00",
        }
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/dev/1", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "HN Story"

    def test_sync_dev(self, client, mock_db, mock_redis, auth_headers):
        """Test triggering dev sync."""
        with patch("app.routes.dev.sync_dev_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id="task-456")

            response = client.post("/api/dev/sync", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "queued"


class TestDigestRoutes:
    """Tests for digest API routes."""

    def test_get_digest(self, client, mock_db, mock_redis, auth_headers):
        """Test getting digest."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = {
            "tenant_id": "test-tenant-id",
            "date": "2025-01-15",
            "text": "Daily digest content",
            "created_at": "2025-01-15T00:00:00+00:00",
        }
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/digest", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["text"] == "Daily digest content"

    def test_get_digest_not_found(self, client, mock_db, mock_redis, auth_headers):
        """Test getting digest when none exists."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = None
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/digest", headers=auth_headers)

        assert response.status_code == 404

    def test_build_digest(self, client, mock_db, mock_redis, auth_headers):
        """Test triggering digest build."""
        with patch("app.routes.digest.build_digest_task") as mock_task:
            mock_task.delay.return_value = MagicMock(id="task-789")

            response = client.post("/api/digest/build", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "queued"


class TestWebhookRoutes:
    """Tests for webhook API routes."""

    def test_github_webhook(self, client, mock_db, mock_redis):
        """Test GitHub webhook endpoint."""
        payload = {
            "action": "opened",
            "repository": {"full_name": "owner/repo"},
            "sender": {"login": "user"},
        }

        signature, body = generate_github_signature(payload)

        # Webhooks don't require auth (they have their own verification)
        response = client.post(
            "/api/webhooks/github",
            content=body,
            headers={
                "X-GitHub-Event": "issues",
                "X-GitHub-Delivery": "delivery-123",
                "X-Hub-Signature-256": signature,
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "received"
        assert data["event"] == "issues"

    def test_github_webhook_push_event(self, client, mock_db, mock_redis):
        """Test GitHub webhook with push event."""
        payload = {
            "repository": {"full_name": "owner/repo"},
            "ref": "refs/heads/main",
        }

        signature, body = generate_github_signature(payload)

        response = client.post(
            "/api/webhooks/github",
            content=body,
            headers={
                "X-GitHub-Event": "push",
                "X-GitHub-Delivery": "delivery-123",
                "X-Hub-Signature-256": signature,
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["event"] == "push"

    def test_github_webhook_release_event(self, client, mock_db, mock_redis):
        """Test GitHub webhook with release event."""
        payload = {
            "repository": {"full_name": "owner/repo"},
            "release": {"tag_name": "v1.0.0"},
        }

        signature, body = generate_github_signature(payload)

        response = client.post(
            "/api/webhooks/github",
            content=body,
            headers={
                "X-GitHub-Event": "release",
                "X-GitHub-Delivery": "delivery-123",
                "X-Hub-Signature-256": signature,
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["event"] == "release"

    def test_github_webhook_invalid_signature(self, client, mock_db, mock_redis):
        """Test GitHub webhook with invalid signature."""
        payload = {"action": "opened", "repository": {"full_name": "owner/repo"}}
        body = json.dumps(payload, separators=(",", ":")).encode()

        response = client.post(
            "/api/webhooks/github",
            content=body,
            headers={
                "X-GitHub-Event": "issues",
                "X-Hub-Signature-256": "sha256=invalid-signature",
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 401

    def test_epic_webhook(self, client, mock_db, mock_redis):
        """Test Epic webhook endpoint."""
        payload = {
            "eventType": "free_game_promotion",
            "offerId": "offer-123",
        }

        signature, body = generate_epic_signature(payload)

        response = client.post(
            "/api/webhooks/epic",
            content=body,
            headers={"X-Epic-Signature": signature, "Content-Type": "application/json"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "received"
        assert data["event"] == "free_game_promotion"

    def test_epic_webhook_invalid_signature(self, client, mock_db, mock_redis):
        """Test Epic webhook with invalid signature."""
        payload = {"eventType": "free_game_promotion", "offerId": "offer-123"}
        body = json.dumps(payload, separators=(",", ":")).encode()

        response = client.post(
            "/api/webhooks/epic",
            content=body,
            headers={
                "X-Epic-Signature": "invalid-signature",
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 401

    def test_generic_webhook(self, client, mock_db, mock_redis, auth_headers):
        """Test generic webhook endpoint."""
        payload = {"custom": "data"}

        response = client.post(
            "/api/webhooks/generic?source=custom",
            json=payload,
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "received"
        assert data["source"] == "custom"


class TestSettingsRoutes:
    """Tests for settings API routes."""

    def test_get_settings(self, client, mock_db, mock_redis, auth_headers):
        """Test getting user settings."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = {
            "id": "test-tenant-id",
            "name": "Test",
            "slug": "test",
            "settings": '{"theme": "dark"}',
            "created_at": "2025-01-01T00:00:00+00:00",
        }
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/settings", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert "theme" in data["settings"]

    def test_update_settings(self, client, mock_db, mock_redis, auth_headers):
        """Test updating user settings."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = {
            "id": "test-tenant-id",
            "name": "Test",
            "slug": "test",
            "settings": '{"theme": "light"}',
            "created_at": "2025-01-01T00:00:00+00:00",
        }
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.put(
            "/api/settings",
            json={"settings": {"theme": "light", "notifications": True}},
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["settings"]["theme"] == "light"


class TestChatRoutes:
    """Tests for chat API routes."""

    def test_chat(self, client, mock_db, mock_redis, auth_headers):
        """Test chat endpoint."""
        with patch("app.routes.chat.openai.ChatCompletion.create") as mock_llm:
            mock_llm.return_value = MagicMock(
                choices=[MagicMock(message=MagicMock(content="AI response"))],
                usage=MagicMock(total_tokens=50),
            )

            response = client.post(
                "/api/chat",
                json={"message": "Hello", "model": "auto"},
                headers=auth_headers,
            )

        assert response.status_code == 200
        data = response.json()
        assert "response" in data
        assert data["response"] == "AI response"

    def test_chat_token_budget_exceeded(self, client, mock_db, mock_redis, auth_headers):
        """Test chat when token budget exceeded."""
        mock_redis["get"].return_value = 100000  # At budget

        with patch("app.routes.chat.LLM_TOKEN_BUDGET_PER_TENANT", 100000):
            response = client.post(
                "/api/chat",
                json={"message": "Hello"},
                headers=auth_headers,
            )

        assert response.status_code == 429  # Too many requests
        assert "budget" in response.json()["detail"].lower()


class TestSPAFallback:
    """Tests for SPA fallback middleware."""

    def test_spa_fallback_root(self, client):
        """Test SPA fallback for root path."""
        with patch("os.path.exists", return_value=True):
            with patch("fastapi.responses.FileResponse") as mock_file_response:
                mock_file_response.return_value = MagicMock(status_code=200)

                response = client.get("/")

        assert response.status_code == 200

    def test_spa_fallback_nested(self, client):
        """Test SPA fallback for nested path."""
        with patch("os.path.exists", return_value=True):
            with patch("fastapi.responses.FileResponse") as mock_file_response:
                mock_file_response.return_value = MagicMock(status_code=200)

                response = client.get("/dashboard/games")

        assert response.status_code == 200

    def test_api_paths_not_fallback(self, client, mock_db, mock_redis):
        """Test API paths don't fallback to SPA."""
        response = client.get("/api/nonexistent")

        # Should return 404, not serve index.html
        assert response.status_code == 404


class TestCorrelationMiddleware:
    """Tests for correlation ID middleware."""

    def test_correlation_id_header(self, client, mock_db, mock_redis, auth_headers):
        """Test correlation ID is added to response."""
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/games", headers=auth_headers)

        assert "X-Correlation-ID" in response.headers
        assert len(response.headers["X-Correlation-ID"]) == 8

    def test_correlation_id_from_request(self, client, mock_db, mock_redis, auth_headers):
        """Test correlation ID from request header is used."""
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        headers = auth_headers.copy()
        headers["X-Correlation-ID"] = "custom-correlation-id"

        response = client.get("/api/games", headers=headers)

        assert response.headers["X-Correlation-ID"] == "custom-correlation-id"


class TestTenantMiddleware:
    """Tests for tenant middleware."""

    def test_tenant_from_token(self, client, mock_db, mock_redis, auth_headers):
        """Test tenant context is set from token."""
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/games", headers=auth_headers)

        assert response.status_code == 200
        # Tenant context should be set during request

    def test_no_tenant_without_auth(self, client, mock_db, mock_redis):
        """Test no tenant context without auth."""
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/games")

        # Should still work but use default tenant
        assert response.status_code in (200, 401)  # Depends on route auth requirement


class TestErrorHandling:
    """Tests for error handling."""

    def test_404_for_unknown_route(self, client):
        """Test 404 for unknown API route."""
        response = client.get("/api/unknown/route")

        assert response.status_code == 404

    def test_500_handling(self, client, mock_db, mock_redis, auth_headers):
        """Test 500 error handling."""
        mock_cursor = MagicMock()
        mock_cursor.fetchall.side_effect = Exception("Database error")
        mock_db.cursor.return_value = mock_cursor
        mock_db.execute.return_value = mock_cursor

        response = client.get("/api/games", headers=auth_headers)

        assert response.status_code == 500
