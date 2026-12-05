from fastapi import APIRouter, Depends, HTTPException, Query

from app import db as db_module
from app.auth import get_current_tenant
from app.services.deals import fetch_deals
from app.services.weather import fetch_weather
from app.tasks import sync_dev_task

router = APIRouter()


@router.get("/dev")
def list_dev(tenant_id: str = Depends(get_current_tenant)):
    conn = db_module.get_conn()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM dev_items WHERE tenant_id = ? ORDER BY fetched_at DESC",
                (tenant_id,),
            ).fetchall()
        ]
    finally:
        conn.close()
    return rows


@router.get("/dev/{dev_id}")
def get_dev_item(dev_id: int, tenant_id: str = Depends(get_current_tenant)):
    conn = db_module.get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM dev_items WHERE id = ? AND tenant_id = ?",
            (dev_id, tenant_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Item not found")
        return dict(row)
    finally:
        conn.close()


@router.get("/deals")
def deals(tenant_id: str = Depends(get_current_tenant)):
    return fetch_deals()


@router.get("/weather")
def weather(
    lat: float = Query(40.7128),
    lon: float = Query(-74.0060),
    tenant_id: str = Depends(get_current_tenant),
):
    return fetch_weather(lat, lon)


@router.post("/dev/sync")
def sync_dev_route(tenant_id: str = Depends(get_current_tenant)):
    task = sync_dev_task.delay()
    return {"status": "queued", "task_id": task.id}
