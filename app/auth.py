import base64
import hashlib
import logging
import os
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt

from app.config import (
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
    JWT_ALGORITHM,
    JWT_REFRESH_TOKEN_EXPIRE_DAYS,
    JWT_SECRET_KEY,
)

logger = logging.getLogger(__name__)

current_tenant_id_var: ContextVar[str | None] = ContextVar("current_tenant_id", default=None)
current_user_id_var: ContextVar[str | None] = ContextVar("current_user_id", default=None)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def hash_password(password: str) -> str:
    salt = base64.b64encode(os.urandom(16)).decode()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return f"pbkdf2_sha256${salt}${base64.b64encode(dk).decode()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        parts = hashed_password.split("$")
        if parts[0] != "pbkdf2_sha256" or len(parts) != 3:
            return False
        _, salt, dk_b64 = parts
        dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode(), salt.encode(), 100000)
        return dk == base64.b64decode(dk_b64)
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(minutes=JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def create_refresh_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(UTC) + timedelta(days=JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload
    except JWTError as e:
        logger.warning("Token decode failed: %s", e)
        return None


def create_token_pair(user_id: str, tenant_id: str, email: str, role: str) -> dict:
    access_token = create_access_token({"sub": user_id, "tenant_id": tenant_id, "email": email, "role": role})
    refresh_token = create_refresh_token({"sub": user_id, "tenant_id": tenant_id, "email": email, "role": role})
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


def refresh_access_token(refresh_token: str) -> dict | None:
    payload = decode_token(refresh_token)
    if not payload or payload.get("type") != "refresh":
        return None
    user_id = payload.get("sub")
    tenant_id = payload.get("tenant_id")
    email = payload.get("email")
    role = payload.get("role")
    if not all([user_id, tenant_id, email, role]):
        return None
    assert user_id is not None
    assert tenant_id is not None
    assert email is not None
    assert role is not None
    return create_token_pair(user_id, tenant_id, email, role)


def get_tenant_id_from_token(token: str) -> str | None:
    payload = decode_token(token)
    if payload:
        return payload.get("tenant_id")
    return None


async def get_current_user(token: str = Depends(oauth2_scheme)):
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    tenant_id = payload.get("tenant_id")
    user_id = payload.get("sub")
    assert tenant_id is not None
    assert user_id is not None
    set_tenant_context(tenant_id, user_id)
    return payload


from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

http_bearer = HTTPBearer(auto_error=False)


async def get_current_tenant(
    credentials: HTTPAuthorizationCredentials | None = Depends(http_bearer),
):
    """Get current tenant ID from token, or use default tenant for anonymous access."""
    if credentials is None:
        from app.config import DEFAULT_TENANT_ID

        return DEFAULT_TENANT_ID

    token = credentials.credentials
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        from app.config import DEFAULT_TENANT_ID

        return DEFAULT_TENANT_ID
    return payload.get("tenant_id") or DEFAULT_TENANT_ID


def set_tenant_context(tenant_id: str, user_id: str | None = None):
    current_tenant_id_var.set(tenant_id)
    if user_id:
        current_user_id_var.set(user_id)


def clear_tenant_context():
    current_tenant_id_var.set(None)
    current_user_id_var.set(None)
