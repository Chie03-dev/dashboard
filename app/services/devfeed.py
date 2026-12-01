import logging

from app.config import HN_LIMIT
from app.db import get_conn, now_iso
from app.fetchers import FetchStatus, fetcher_registry

logger = logging.getLogger(__name__)


def fetch_hn():
    """Fetch HackerNews items using the fetcher registry."""
    out = []
    hn_fetcher = fetcher_registry.get("hackernews")
    if hn_fetcher:
        try:
            result = hn_fetcher.fetch_with_retry()
            if result.status in (FetchStatus.SUCCESS, FetchStatus.SKIPPED, FetchStatus.CACHED):
                out.extend(result.items[:HN_LIMIT])
            if result.status == FetchStatus.FAILED:
                logger.warning("HackerNews fetcher failed: %s", result.error)
        except Exception:
            logger.warning("HackerNews fetcher error")
    return out


def fetch_github():
    """Fetch GitHub notifications using the fetcher registry."""
    out = []
    github_fetcher = fetcher_registry.get("github")
    if github_fetcher:
        try:
            result = github_fetcher.fetch_with_retry()
            if result.status in (FetchStatus.SUCCESS, FetchStatus.SKIPPED, FetchStatus.CACHED):
                out.extend(result.items)
            if result.status == FetchStatus.FAILED:
                logger.warning("GitHub fetcher failed: %s", result.error)
        except Exception as e:
            logger.warning("GitHub fetcher error: %s", e)
    return out


def fetch_all_dev():
    return fetch_hn() + fetch_github()


def _get_tenant_id(conn):
    """Get current tenant_id from connection context."""
    try:
        if hasattr(conn, 'cursor'):
            # PostgreSQL
            with conn.cursor() as cur:
                cur.execute("SELECT current_setting('app.current_tenant', true)")
                result = cur.fetchone()
                if result and result[0]:
                    return result[0]
    except Exception:
        logger.exception("Failed to get tenant ID from token")
    from app.config import DEFAULT_TENANT_ID
    return DEFAULT_TENANT_ID


def sync_dev():
    items = fetch_all_dev()
    conn = get_conn()
    try:
        tenant_id = _get_tenant_id(conn)
        for it in items:
            row = conn.execute(
                "SELECT id FROM dev_items WHERE tenant_id = ? AND source = ? AND external_id = ?",
                (tenant_id, it["source"], it["external_id"]),
            ).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO dev_items (tenant_id, source, external_id, title, url, fetched_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (tenant_id, it["source"], it["external_id"], it["title"], it["url"], now_iso()),
                )
            else:
                conn.execute(
                    "UPDATE dev_items SET title = ?, url = ?, fetched_at = ? WHERE tenant_id = ? AND source = ? AND external_id = ?",
                    (it["title"], it["url"], now_iso(), tenant_id, it["source"], it["external_id"]),
                )
        conn.commit()
    finally:
        conn.close()
    return items


fetch_dev = sync_dev
