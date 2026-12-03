from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.auth import get_current_tenant
from app.db import _use_postgres, get_conn
from app.services.games import sync_games

# SQL placeholder style: %s for PostgreSQL, ? for SQLite
PH = "%s" if _use_postgres else "?"

router = APIRouter()


class WishlistIn(BaseModel):
    name: str


def _get_tenant_id():
    """Get tenant_id from current request context."""
    from app.auth import current_tenant_id_var

    return current_tenant_id_var.get()


@router.get("/games")
def list_games(
    tenant_id: str = Depends(get_current_tenant),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    conn = get_conn()
    try:
        # Get total count for pagination
        count_rows = [
            dict(r)
            for r in conn.execute(
                f"SELECT COUNT(*) as count FROM games WHERE tenant_id = {PH}",
                (tenant_id,),
            ).fetchone()
        ]

        rows = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM games WHERE tenant_id = {PH} ORDER BY created_at DESC LIMIT {PH} OFFSET {PH}",
                (tenant_id, limit, offset),
            ).fetchall()
        ]
    finally:
        conn.close()
    return rows


@router.post("/refresh")
def refresh(tenant_id: str = Depends(get_current_tenant)):
    try:
        sync_games()
    except Exception:
        pass
    from app.services.devfeed import sync_dev

    try:
        sync_dev()
    except Exception:
        pass
    return {"ok": True}


@router.get("/wishlist")
def list_wishlist(tenant_id: str = Depends(get_current_tenant)):
    conn = get_conn()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM wishlist WHERE tenant_id = {PH} ORDER BY created_at DESC",
                (tenant_id,),
            ).fetchall()
        ]
    finally:
        conn.close()
    return rows


@router.post("/wishlist")
def add_wishlist(item: WishlistIn, tenant_id: str = Depends(get_current_tenant)):
    name = (item.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name required")
    conn = get_conn()
    try:
        conn.execute(
            f"INSERT OR IGNORE INTO wishlist (tenant_id, name, created_at) VALUES ({PH}, {PH}, {PH})",
            (tenant_id, name, __import__("datetime").datetime.utcnow().isoformat()),
        )
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "name": name}


@router.delete("/wishlist/{item_id}")
def delete_wishlist(item_id: int, tenant_id: str = Depends(get_current_tenant)):
    conn = get_conn()
    try:
        conn.execute(
            f"DELETE FROM wishlist WHERE id = {PH} AND tenant_id = {PH}",
            (item_id, tenant_id),
        )
        conn.commit()
    finally:
        conn.close()
    return {"ok": True}
