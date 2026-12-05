import logging
from datetime import UTC, datetime, timedelta

from app import cache as cache_module
from app import db as db_module
from app.fetchers import FetchStatus, fetcher_registry
from app.db import now_iso
from app.http_clients import get_epic_client, get_gamerpower_client

logger = logging.getLogger(__name__)


def fetch_gamerpower():
    """Fetch free games from GamerPower API (backward-compat)."""
    cache_k = "gamerpower:games"
    cached = cache_module.get(cache_k)
    if cached is not None:
        return cached

    try:
        client = get_gamerpower_client()
        response = client.get("/api/free-gives")
        data = response.json() or []
        items = []
        for g in data:
            items.append(
                {
                    "source": "gamerpower",
                    "external_id": str(g.get("id", "")),
                    "title": g.get("title", ""),
                    "platform": g.get("platforms", ""),
                    "url": g.get("open_giveaway_url", ""),
                    "thumbnail": g.get("thumbnail"),
                    "category": g.get("type", ""),
                    "end_date": g.get("end_date", ""),
                }
            )
        cache_module.set(cache_k, items)
        return items
    except Exception as e:
        logger.warning("GamerPower fetch failed: %s", e)
        return []


def fetch_epic():
    """Fetch free games from Epic Games API (backward-compat)."""
    cache_k = "epic:games"
    cached = cache_module.get(cache_k)
    if cached is not None:
        return cached

    try:
        client = get_epic_client()
        response = client.get("/freeGamesPromotions?locale=en-US&country=US&allowCountries=US")
        data = response.json() or {}
        elements = data.get("data", {}).get("Catalog", {}).get("searchStore", {}).get("elements", [])
        items = []
        for el in elements:
            items.append(
                {
                    "source": "epic",
                    "external_id": str(el.get("id", "")),
                    "title": el.get("title", ""),
                    "platform": el.get("offerType", ""),
                    "url": "",
                    "thumbnail": None,
                    "category": "Game",
                    "end_date": "",
                }
            )
        cache_module.set(cache_k, items)
        return items
    except Exception as e:
        logger.warning("Epic fetch failed: %s", e)
        return []


def fetch_all_games():
    """Fetch free games from all sources (backward-compat)."""
    items = []
    items.extend(fetch_gamerpower())
    items.extend(fetch_epic())
    return items


def _get_tenant_id(conn):
    """Get current tenant_id from connection context."""
    try:
        if hasattr(conn, "cursor"):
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


def sync_games():
    from app.services import notifier

    items = fetch_all_games()
    conn = db_module.get_conn()
    new_items = []
    try:
        tenant_id = _get_tenant_id(conn)
        for g in items:
            row = conn.execute(
                "SELECT id FROM games WHERE tenant_id = ? AND source = ? AND external_id = ?",
                (tenant_id, g["source"], g["external_id"]),
            ).fetchone()
            if row is None:
                conn.execute(
                    """INSERT INTO games (tenant_id, source, external_id, title, platform, url, thumbnail, category, end_date, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        tenant_id,
                        g["source"],
                        g["external_id"],
                        g["title"],
                        g["platform"],
                        g["url"],
                        g.get("thumbnail"),
                        g.get("category"),
                        g["end_date"],
                        now_iso(),
                    ),
                )
                new_items.append(g)
            else:
                conn.execute(
                    """UPDATE games SET title=?, platform=?, url=?, thumbnail=?, category=?, end_date=?
                       WHERE tenant_id = ? AND source=? AND external_id=?""",
                    (
                        g["title"],
                        g["platform"],
                        g["url"],
                        g.get("thumbnail"),
                        g.get("category"),
                        g["end_date"],
                        tenant_id,
                        g["source"],
                        g["external_id"],
                    ),
                )
        conn.commit()
    finally:
        conn.close()

    for g in new_items:
        try:
            notifier.notify_new_game(g)
        except Exception:
            logger.error("notify_new_game failed")
        # mark notified
        try:
            conn = db_module.get_conn()
            try:
                conn.execute(
                    "UPDATE games SET notified_at=? WHERE tenant_id = ? AND source=? AND external_id=?",
                    (now_iso(), tenant_id, g["source"], g["external_id"]),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception:
            logger.error("mark notified failed")

    # wishlist matches
    try:
        conn = db_module.get_conn()
        try:
            names = [
                r["name"]
                for r in conn.execute("SELECT name FROM wishlist WHERE tenant_id = ?", (tenant_id,)).fetchall()
            ]
            if names:
                rows = conn.execute(
                    "SELECT source, external_id, title, platform, url, end_date, wishlist_notified_at FROM games WHERE tenant_id = ?",
                    (tenant_id,),
                ).fetchall()
                for row in rows:
                    if row["wishlist_notified_at"]:
                        continue
                    title_l = (row["title"] or "").lower()
                    if any(n.lower() in title_l for n in names):
                        game = {
                            "source": row["source"],
                            "external_id": row["external_id"],
                            "title": row["title"],
                            "platform": row["platform"],
                            "url": row["url"],
                            "end_date": row["end_date"],
                        }
                        notifier.notify_wishlist(game)
                        conn.execute(
                            "UPDATE games SET wishlist_notified_at=? WHERE tenant_id = ? AND source=? AND external_id=?",
                            (now_iso(), tenant_id, row["source"], row["external_id"]),
                        )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        logger.error("wishlist matching failed")

    # reminders
    try:
        _send_reminders(tenant_id)
    except Exception:
        logger.error("reminders failed")

    return items


fetch_games = sync_games


def _parse_end(end):
    if not end:
        return None
    try:
        dt = datetime.fromisoformat(str(end))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt
    except Exception:
        return None


def _send_reminders(tenant_id: str):
    from app.config import REMINDER_HOURS
    from app.services import notifier

    conn = db_module.get_conn()
    try:
        rows = conn.execute(
            "SELECT source, external_id, title, platform, url, end_date, reminder_sent_at FROM games WHERE tenant_id = ? AND reminder_sent_at IS NULL",
            (tenant_id,),
        ).fetchall()
    finally:
        conn.close()

    now = datetime.now(UTC)
    window = now + timedelta(hours=REMINDER_HOURS)
    to_mark = []
    for row in rows:
        end = _parse_end(row["end_date"])
        if end is None:
            continue
        if now < end <= window:
            game = {
                "source": row["source"],
                "external_id": row["external_id"],
                "title": row["title"],
                "platform": row["platform"],
                "url": row["url"],
                "end_date": row["end_date"],
            }
            try:
                notifier.notify_reminder(game)
            except Exception as e:
                logger.error("notify_reminder failed")
                continue
            to_mark.append((row["source"], row["external_id"]))

    if to_mark:
        conn = db_module.get_conn()
        try:
            for source, external_id in to_mark:
                conn.execute(
                    "UPDATE games SET reminder_sent_at=? WHERE tenant_id = ? AND source=? AND external_id=?",
                    (now_iso(), tenant_id, source, external_id),
                )
            conn.commit()
        finally:
            conn.close()
