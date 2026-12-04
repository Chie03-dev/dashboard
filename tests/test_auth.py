from datetime import timedelta

import pytest

from app.auth import (
    clear_tenant_context,
    create_access_token,
    create_refresh_token,
    create_token_pair,
    current_tenant_id_var,
    current_user_id_var,
    decode_token,
    get_tenant_id_from_token,
    hash_password,
    refresh_access_token,
    set_tenant_context,
    verify_password,
)


class TestAuthPassword:
    """Tests for password hashing and verification."""

    def test_hash_password(self):
        """Test password hashing produces different hashes."""
        password = "test-password-123"
        hash1 = hash_password(password)
        hash2 = hash_password(password)

        assert hash1 != hash2  # Should use salt
        assert hash1.startswith("pbkdf2_sha256$")

    def test_verify_password_correct(self):
        """Test verifying correct password."""
        password = "test-password-123"
        hashed = hash_password(password)

        assert verify_password(password, hashed) is True

    def test_verify_password_incorrect(self):
        """Test verifying incorrect password."""
        password = "test-password-123"
        wrong_password = "wrong-password"
        hashed = hash_password(password)

        assert verify_password(wrong_password, hashed) is False

    def test_verify_password_invalid_hash(self):
        """Test verifying with invalid hash."""
        assert verify_password("password", "invalid-hash") is False


class TestAuthTokens:
    """Tests for JWT token creation and decoding."""

    def test_create_access_token(self):
        """Test creating access token."""
        data = {
            "sub": "user123",
            "tenant_id": "tenant123",
            "email": "test@example.com",
            "role": "user",
        }
        token = create_access_token(data)

        assert token is not None
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_access_token_custom_expiry(self):
        """Test creating access token with custom expiry."""
        data = {"sub": "user123"}
        expires = timedelta(hours=2)
        token = create_access_token(data, expires_delta=expires)

        payload = decode_token(token)
        assert payload is not None
        assert payload["sub"] == "user123"

    def test_create_refresh_token(self):
        """Test creating refresh token."""
        data = {
            "sub": "user123",
            "tenant_id": "tenant123",
            "email": "test@example.com",
            "role": "user",
        }
        token = create_refresh_token(data)

        assert token is not None
        payload = decode_token(token)
        assert payload is not None
        assert payload["type"] == "refresh"

    def test_decode_token_valid(self):
        """Test decoding valid token."""
        data = {"sub": "user123", "tenant_id": "tenant123"}
        token = create_access_token(data)

        payload = decode_token(token)

        assert payload is not None
        assert payload["sub"] == "user123"
        assert payload["tenant_id"] == "tenant123"
        assert payload["type"] == "access"

    def test_decode_token_invalid(self):
        """Test decoding invalid token."""
        payload = decode_token("invalid.token.string")
        assert payload is None

    def test_decode_token_expired(self):
        """Test decoding expired token."""
        data = {"sub": "user123"}
        expires = timedelta(seconds=-1)  # Already expired
        token = create_access_token(data, expires_delta=expires)

        payload = decode_token(token)
        assert payload is None

    def test_create_token_pair(self):
        """Test creating access and refresh token pair."""
        tokens = create_token_pair(
            user_id="user123",
            tenant_id="tenant123",
            email="test@example.com",
            role="admin",
        )

        assert "access_token" in tokens
        assert "refresh_token" in tokens
        assert tokens["token_type"] == "bearer"
        assert tokens["expires_in"] > 0

        # Verify both tokens decode correctly
        access_payload = decode_token(tokens["access_token"])
        refresh_payload = decode_token(tokens["refresh_token"])

        assert access_payload["type"] == "access"
        assert refresh_payload["type"] == "refresh"
        assert access_payload["sub"] == "user123"
        assert refresh_payload["sub"] == "user123"

    def test_refresh_access_token_valid(self):
        """Test refreshing access token with valid refresh token."""
        tokens = create_token_pair(
            user_id="user123",
            tenant_id="tenant123",
            email="test@example.com",
            role="user",
        )

        new_tokens = refresh_access_token(tokens["refresh_token"])

        assert new_tokens is not None
        assert "access_token" in new_tokens
        assert "refresh_token" in new_tokens

        # New access token should be valid
        payload = decode_token(new_tokens["access_token"])
        assert payload["sub"] == "user123"

    def test_refresh_access_token_invalid(self):
        """Test refreshing with invalid refresh token."""
        result = refresh_access_token("invalid.token")
        assert result is None

    def test_refresh_access_token_wrong_type(self):
        """Test refreshing with access token instead of refresh token."""
        tokens = create_token_pair(
            user_id="user123",
            tenant_id="tenant123",
            email="test@example.com",
            role="user",
        )

        # Try to refresh using access token
        result = refresh_access_token(tokens["access_token"])
        assert result is None

    def test_get_tenant_id_from_token(self):
        """Test extracting tenant ID from token."""
        tokens = create_token_pair(
            user_id="user123",
            tenant_id="tenant123",
            email="test@example.com",
            role="user",
        )

        tenant_id = get_tenant_id_from_token(tokens["access_token"])
        assert tenant_id == "tenant123"

        # Invalid token
        assert get_tenant_id_from_token("invalid") is None


class TestTenantContext:
    """Tests for tenant context management."""

    def test_set_and_get_tenant_context(self):
        """Test setting and getting tenant context."""
        set_tenant_context("tenant123", "user123")

        assert current_tenant_id_var.get() == "tenant123"
        assert current_user_id_var.get() == "user123"

    def test_set_tenant_context_without_user(self):
        """Test setting tenant context without user ID."""
        set_tenant_context("tenant123")

        assert current_tenant_id_var.get() == "tenant123"
        assert current_user_id_var.get() is None

    def test_clear_tenant_context(self):
        """Test clearing tenant context."""
        set_tenant_context("tenant123", "user123")
        clear_tenant_context()

        assert current_tenant_id_var.get() is None
        assert current_user_id_var.get() is None


class TestAuthRoutes:
    """Tests for auth routes (requires FastAPI test client)."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient

        from app.main import app

        return TestClient(app)

    def test_register_new_user(self, client, mock_db):
        """Test user registration."""
        response = client.post(
            "/api/auth/register",
            json={
                "email": "newuser@example.com",
                "password": "securepassword123",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    def test_register_with_tenant(self, client, mock_db):
        """Test user registration with new tenant."""
        response = client.post(
            "/api/auth/register",
            json={
                "email": "tenantuser@example.com",
                "password": "securepassword123",
                "tenant_slug": "my-tenant",
                "tenant_name": "My Tenant",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data

    def test_register_duplicate_email(self, client, mock_db):
        """Test registering with duplicate email fails."""
        # First registration
        client.post("/api/auth/register", json={"email": "dup@example.com", "password": "pass"})

        # Second registration with same email
        response = client.post("/api/auth/register", json={"email": "dup@example.com", "password": "pass"})

        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]

    def test_login_success(self, client, mock_db):
        """Test successful login."""
        # First register
        client.post(
            "/api/auth/register",
            json={"email": "login@example.com", "password": "password123"},
        )

        # Then login
        response = client.post(
            "/api/auth/login",
            data={"username": "login@example.com", "password": "password123"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data

    def test_login_invalid_credentials(self, client, mock_db):
        """Test login with invalid credentials."""
        response = client.post(
            "/api/auth/login",
            data={"username": "nonexistent@example.com", "password": "wrongpass"},
        )

        assert response.status_code == 401
        assert "Invalid credentials" in response.json()["detail"]

    def test_refresh_token(self, client, mock_db):
        """Test refreshing access token."""
        # Register and get tokens
        reg_response = client.post(
            "/api/auth/register",
            json={"email": "refresh@example.com", "password": "password123"},
        )
        tokens = reg_response.json()

        # Refresh
        response = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["access_token"] != tokens["access_token"]  # New token

    def test_refresh_invalid_token(self, client, mock_db):
        """Test refreshing with invalid token."""
        response = client.post("/api/auth/refresh", json={"refresh_token": "invalid"})

        assert response.status_code == 401

    def test_get_me(self, client, mock_db, auth_headers):
        """Test getting current user info."""
        response = client.get("/api/auth/me", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "test@example.com"
        assert data["role"] == "admin"

    def test_get_me_no_auth(self, client, mock_db):
        """Test getting user info without auth."""
        response = client.get("/api/auth/me")

        assert response.status_code == 401

    def test_create_tenant_admin(self, client, mock_db, auth_headers):
        """Test creating tenant as admin."""
        response = client.post(
            "/api/auth/tenants",
            json={"name": "New Tenant", "slug": "new-tenant"},
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "New Tenant"
        assert data["slug"] == "new-tenant"

    def test_create_tenant_non_admin(self, client, mock_db):
        """Test creating tenant as non-admin fails."""
        from app.auth import create_token_pair

        user_tokens = create_token_pair(
            user_id="user123",
            tenant_id="tenant123",
            email="user@example.com",
            role="user",
        )
        user_headers = {"Authorization": f"Bearer {user_tokens['access_token']}"}

        response = client.post(
            "/api/auth/tenants",
            json={"name": "New Tenant", "slug": "new-tenant"},
            headers=user_headers,
        )

        assert response.status_code == 403

    def test_list_tenants_admin(self, client, mock_db, auth_headers):
        """Test listing tenants as admin."""
        response = client.get("/api/auth/tenants", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    def test_get_tenant(self, client, mock_db, auth_headers):
        """Test getting specific tenant."""
        response = client.get("/api/auth/tenants/test-tenant-id", headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert "id" in data

    def test_update_tenant(self, client, mock_db, auth_headers):
        """Test updating tenant."""
        response = client.put(
            "/api/auth/tenants/test-tenant-id",
            json={"name": "Updated Name", "settings": {"key": "value"}},
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated Name"
