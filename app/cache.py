import json
import logging
from typing import Any

import redis

from app.config import REDIS_URL

logger = logging.getLogger(__name__)

_redis: redis.Redis | None = None
_redis_client = _redis  # backward-compat alias for tests
_redis_available = False


def _get_redis() -> redis.Redis | None:
    global _redis, _redis_available
    if _redis is not None:
        return _redis

    url = REDIS_URL
    if not url:
        logger.info("REDIS_URL not set; caching disabled")
        return None

    try:
        _redis = redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
        _redis.ping()
        _redis_available = True
        logger.info("Redis connected at %s", url)
    except Exception:
        logger.warning("Redis unavailable; falling back to no cache")
        _redis = None
        _redis_available = False
    return _redis


def is_available() -> bool:
    client = _get_redis()
    if not client:
        return False
    try:
        client.ping()
        return True
    except Exception:
        return False


def get(key: str) -> Any | None:
    client = _get_redis()
    if not client:
        return None
    try:
        val = client.get(key)
        if val is None:
            return None
        return json.loads(val)
    except (json.JSONDecodeError, ValueError):
        return val if isinstance(val, str) else val.decode() if isinstance(val, bytes) else None
    except Exception as e:
        logger.warning("Redis GET failed for %s: %s", key, e)
        return None


def set(key: str, value: Any, ttl: int = 3600) -> bool:
    client = _get_redis()
    if not client:
        return False
    try:
        client.setex(key, ttl, json.dumps(value, default=str))
        return True
    except Exception as e:
        logger.warning("Redis SET failed for %s: %s", key, e)
        return False


def delete(key: str) -> bool:
    client = _get_redis()
    if not client:
        return False
    try:
        client.delete(key)
        return True
    except Exception as e:
        logger.warning("Redis DELETE failed for %s: %s", key, e)
        return False


def clear_pattern(pattern: str) -> int:
    client = _get_redis()
    if not client:
        return 0
    try:
        keys = client.keys(pattern)
        if keys:
            return client.delete(*keys)
        return 0
    except Exception as e:
        logger.warning("Redis CLEAR PATTERN failed for %s: %s", pattern, e)
        return 0


def cache_key(prefix: str, *parts: str, tenant_id: str | None = None) -> str:
    if tenant_id is not None:
        parts = (tenant_id, *parts)
    return f"{prefix}:{':'.join(parts)}"


def close() -> None:
    """Close the Redis connection."""
    global _redis, _redis_available
    if _redis is not None:
        try:
            _redis.close()
        except Exception:
            logger.exception("Redis close failed")
        _redis = None
        _redis_available = False
