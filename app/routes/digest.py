
from fastapi import APIRouter, Depends, HTTPException

from app import db as db_module
from app.auth import get_current_tenant
from app.tasks import build_digest_task

router = APIRouter()


@router.get("/digest")
def digest(tenant_id: str = Depends(get_current_tenant)):
    conn = db_module.get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM digests WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 1",
            (tenant_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Digest not found")
        return dict(row)
    finally:
        conn.close()


@router.post("/digest/build")
def build_digest_route(tenant_id: str = Depends(get_current_tenant)):
    task = build_digest_task.delay()
    return {"status": "queued", "task_id": task.id}
