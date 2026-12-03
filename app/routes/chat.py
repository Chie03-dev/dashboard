from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth import get_current_user
from app.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
from app.logging_conf import get_logger

logger = get_logger(__name__)

router = APIRouter()


class ChatIn(BaseModel):
    messages: list[dict]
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
        from openai import OpenAI

        base_url, api_key, model = resolve_llm(payload.model)
        client = OpenAI(base_url=base_url, api_key=api_key or "dummy")
        messages = list(payload.messages or [])
        if payload.system_prompt:
            messages = [{"role": "system", "content": payload.system_prompt}] + messages
        kwargs = {
            "model": model,
            "messages": messages,
            "timeout": payload.timeout or 60,
        }
        if payload.temperature is not None:
            kwargs["temperature"] = payload.temperature
        if payload.max_tokens is not None:
            kwargs["max_tokens"] = payload.max_tokens
        resp = client.chat.completions.create(**kwargs)
        return {"reply": resp.choices[0].message.content or ""}
    except Exception:
        logger.exception("Chat completion failed")
        raise HTTPException(status_code=500, detail="Chat completion failed")
