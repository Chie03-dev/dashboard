from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth import get_current_user
from app import cache
from app.config import (
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_MODEL,
    LLM_TOKEN_BUDGET_PER_TENANT,
)
from app.logging_conf import get_logger

import openai

logger = get_logger(__name__)

router = APIRouter()


class ChatIn(BaseModel):
    message: str | None = None
    messages: list[dict] | None = None
    model: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    system_prompt: str | None = None
    timeout: int | None = None


def resolve_llm(model: str | None = None):
    return LLM_BASE_URL, LLM_API_KEY or "", model or LLM_MODEL


@router.post("/chat")
def chat(payload: ChatIn, user: dict = Depends(get_current_user)):
    try:
        tenant_id = user.get("tenant_id", "default")
        used_raw = cache.get(cache.cache_key("llm_tokens", tenant_id))
        if used_raw is None:
            used = 0
        else:
            try:
                used = int(used_raw)
            except (TypeError, ValueError):
                used = 0
        if used >= LLM_TOKEN_BUDGET_PER_TENANT:
            raise HTTPException(status_code=429, detail="Token budget exceeded")

        base_url, api_key, model = resolve_llm(payload.model)
        messages = []
        if payload.system_prompt:
            messages.append({"role": "system", "content": payload.system_prompt})
        if payload.messages:
            messages.extend(payload.messages)
        if payload.message:
            messages.append({"role": "user", "content": payload.message})

        kwargs = {"model": model, "messages": messages, "timeout": payload.timeout or 60}
        if payload.temperature is not None:
            kwargs["temperature"] = payload.temperature
        if payload.max_tokens is not None:
            kwargs["max_tokens"] = payload.max_tokens

        resp = openai.ChatCompletion.create(**kwargs)  # type: ignore[attr-defined]
        reply = resp.choices[0].message.content or ""

        tokens = getattr(resp, "usage", None)
        if tokens:
            used_tokens = getattr(tokens, "total_tokens", 0)
            cache.set(cache.cache_key("llm_tokens", tenant_id), str(used + used_tokens))

        return {"response": reply}
    except HTTPException:
        raise
    except Exception:
        logger.exception("Chat completion failed")
        raise HTTPException(status_code=500, detail="Chat completion failed")
