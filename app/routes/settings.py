
import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app import db as db_module
from app.auth import get_current_user
from app.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

logger = logging.getLogger(__name__)

router = APIRouter()


def _resolve_llm(base_url=None, api_key=None, model=None):
    return (
        base_url or LLM_BASE_URL,
        (api_key if api_key is not None else LLM_API_KEY) or "",
        model or LLM_MODEL,
    )


class LLMTestIn(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    prompt: str | None = None


@router.post("/llm/test")
def test_llm(payload: LLMTestIn, user: dict = Depends(get_current_user)):
    base_url, api_key, model = _resolve_llm(payload.base_url, payload.api_key, payload.model)
    prompt = (payload.prompt or "Reply with OK.").strip() or "Reply with OK."
    if not api_key:
        return {
            "ok": False,
            "latency_ms": 0,
            "model": model,
            "error": "API key is required (set in settings or server env).",
        }
    start = time.perf_counter()
    try:
        from openai import OpenAI

        client = OpenAI(base_url=base_url, api_key=api_key)
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            timeout=30,
        )
        latency_ms = int((time.perf_counter() - start) * 1000)
        served = getattr(resp, "model", None) or model
        return {"ok": True, "latency_ms": latency_ms, "model": served, "error": None}
    except Exception as e:
        latency_ms = int((time.perf_counter() - start) * 1000)
        return {"ok": False, "latency_ms": latency_ms, "model": model, "error": str(e)}


class SettingsIn(BaseModel):
    settings: dict


@router.get("/settings")
def get_settings(user: dict = Depends(get_current_user)):
    conn = db_module.get_conn()
    try:
        row = conn.execute(
            "SELECT settings FROM tenants WHERE id = ?",
            (user.get("tenant_id"),),
        ).fetchone()
        if not row:
            return {"settings": {}}
        settings_str = row["settings"] if row["settings"] else "{}"
        try:
            return {"settings": json.loads(settings_str)}
        except json.JSONDecodeError:
            return {"settings": {}}
    finally:
        conn.close()


@router.put("/settings")
def update_settings(payload: SettingsIn, user: dict = Depends(get_current_user)):
    conn = db_module.get_conn()
    try:
        settings_json = json.dumps(payload.settings)
        conn.execute(
            "UPDATE tenants SET settings = ? WHERE id = ?",
            (settings_json, user.get("tenant_id")),
        )
        conn.commit()
        return {"ok": True, "settings": payload.settings}
    finally:
        conn.close()
