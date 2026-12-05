import logging
import os

from app import cache as cache_module
from app import db as db_module
from app.config import GITHUB_TOKEN as _config_github_token, HN_LIMIT
from app.db import _get_tenant_id, now_iso
from app.fetchers import FetchStatus, fetcher_registry
from app.http_clients import get_github_client, get_hn_client

logger = logging.getLogger(__name__)

GITHUB_TOKEN = _config_github_token


def fetch_hn():
    """Fetch HackerNews items using the HTTP client (backward-compat)."""
    cache_k = "hn:items"
    cached = cache_module.get(cache_k)
    if cached is not None:
        return cached

    try:
        client = get_hn_client()
        response = client.get("/v0/topstories.json")
        ids = response.json() or []
        items = []
        for sid in ids[:HN_LIMIT]:
            try:
                ir = client.get(f"/v0/item/{sid}.json")
                item = ir.json() or {}
                if not item.get("title"):
                    continue
                if item.get("type") != "story":
                    continue
                items.append(
                    {
                        "source": "hackernews",
                        "external_id": str(item.get("id", "")),
                        "title": item.get("title", ""),
                        "url": item.get("url") or f"https://news.ycombinator.com/item?id={item.get('id')}",
                    }
                )
            except Exception:
                logger.warning("HN item %s failed", sid)
        cache_module.set(cache_k, items)
        return items
    except Exception as e:
        logger.warning("HN fetch failed: %s", e)
        return []


def fetch_github():
    """Fetch GitHub notifications using the HTTP client (backward-compat)."""
    cache_k = "github:notifications"
    cached = cache_module.get(cache_k)
    if isinstance(cached, str):
        return cached

    try:
        client = get_github_client()
        response = client.get(
            "/notifications",
            headers={
                "Authorization": f"token {os.environ.get('GITHUB_TOKEN', '')}",
                "Accept": "application/vnd.github+json",
            },
        )
        data = response.json() or []
        items = []
        for n in data:
            try:
                subject = n.get("subject") or {}
                title = subject.get("title") or n.get("id")
                url = subject.get("url")
                if not url:
                    repo = n.get("repository") or {}
                    url = repo.get("html_url")
                items.append(
                    {
                        "source": "github",
                        "external_id": str(n.get("id", "")),
                        "title": title,
                        "url": url,
                    }
                )
            except Exception:
                logger.warning("GitHub item parse error")
        cache_module.set(cache_k, items)
        return items
    except Exception as e:
        logger.warning("GitHub fetch failed: %s", e)
        return []


def fetch_all_dev():
    return fetch_hn() + fetch_github()


def sync_dev():
    items = fetch_all_dev()
    conn = db_module.get_conn()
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
                    (
                        tenant_id,
                        it["source"],
                        it["external_id"],
                        it["title"],
                        it["url"],
                        now_iso(),
                    ),
                )
            else:
                conn.execute(
                    "UPDATE dev_items SET title = ?, url = ?, fetched_at = ? WHERE tenant_id = ? AND source = ? AND external_id = ?",
                    (
                        it["title"],
                        it["url"],
                        now_iso(),
                        tenant_id,
                        it["source"],
                        it["external_id"],
                    ),
                )
        conn.commit()
    finally:
        conn.close()
    return items


fetch_dev = sync_dev
