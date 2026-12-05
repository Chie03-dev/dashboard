import hashlib
import json
import logging
import os
from datetime import date

import openai
from openai import OpenAI

from app import cache as cache_module
from app import db as db_module
from app.cache import cache_key
from app.config import (
    CACHE_TTL_DIGEST,
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_MODEL_FALLBACK_CHAIN,
    LLM_SEMANTIC_CACHE_TTL,
    LLM_TOKEN_BUDGET_PER_TENANT,
)
from app.db import _get_tenant_id, get_conn, now_iso
from app.services.devfeed import fetch_all_dev
from app.services.games import fetch_all_games

logger = logging.getLogger(__name__)


def _client():
    return OpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY or "dummy")


def _check_token_budget(tenant_id: str, estimated_tokens: int) -> bool:
    """Check if tenant has enough token budget remaining for the month."""
    cache_k = cache_key("llm_tokens", tenant_id)
    current_usage = int(cache_module.get(cache_k) or 0)
    if current_usage + estimated_tokens > LLM_TOKEN_BUDGET_PER_TENANT:
        logger.warning(
            "Token budget exceeded for tenant %s: %d/%d",
            tenant_id,
            current_usage + estimated_tokens,
            LLM_TOKEN_BUDGET_PER_TENANT,
        )
        return False
    return True


def _record_token_usage(tenant_id: str, tokens_used: int):
    """Record token usage for budget tracking."""
    from datetime import datetime

    conn = db_module.get_conn()
    try:
        month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        conn.execute(
            """INSERT INTO llm_usage (tenant_id, month_start, tokens_used, created_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(tenant_id, month_start) DO UPDATE SET tokens_used = tokens_used + ?""",
            (tenant_id, month_start, tokens_used, now_iso(), tokens_used),
        )
        conn.commit()
    finally:
        conn.close()


def _semantic_cache_key(prompt: str) -> str:
    """Generate semantic cache key from prompt."""
    content = json.dumps(prompt, sort_keys=True)
    return hashlib.sha256(content.encode()).hexdigest()[:16]


def _get_semantic_cache(prompt: str) -> str | None:
    """Check semantic cache for similar prompts."""
    cache_k = cache_key("llm_semantic", _semantic_cache_key(prompt))
    return cache_module.get(cache_k)


def _set_semantic_cache(prompt: str, response: str):
    """Store response in semantic cache."""
    cache_k = cache_key("llm_semantic", _semantic_cache_key(prompt))
    cache_module.set(cache_k, response, LLM_SEMANTIC_CACHE_TTL)


def _gather_context(tenant_id: str):
    conn = db_module.get_conn()
    try:
        games = [
            dict(r)
            for r in conn.execute(
                "SELECT title, platform, end_date FROM games WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 30",
                (tenant_id,),
            ).fetchall()
        ]
        dev = [
            dict(r)
            for r in conn.execute(
                "SELECT title, source FROM dev_items WHERE tenant_id = ? ORDER BY fetched_at DESC LIMIT 30",
                (tenant_id,),
            ).fetchall()
        ]
    finally:
        conn.close()
    return games, dev


def _fallback(games, dev):
    lines = ["Daily digest (LLM unavailable):", "", "Free games:"]
    for g in games[:15]:
        lines.append(f"- {g.get('title')} ({g.get('platform')})")
    lines.append("")
    lines.append("Dev feed:")
    for d in dev[:15]:
        lines.append(f"- {d.get('title')} [{d.get('source')}]")
    return "\n".join(lines)


def _call_llm_with_fallback(prompt: str, estimated_tokens: int) -> str | None:
    """Call LLM with model fallback chain."""
    for model in LLM_MODEL_FALLBACK_CHAIN:
        try:
            resp = openai.ChatCompletion.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                timeout=60,
            )
            text = resp.choices[0].message.content
            usage = getattr(resp, "usage", None)
            if usage:
                try:
                    _record_token_usage(_get_tenant_id(db_module.get_conn()), usage.total_tokens)
                except Exception:
                    logger.debug("Token recording failed")
            logger.info("LLM call successful with model: %s", model)
            return text
        except Exception:
            logger.warning("LLM model %s failed", model)
            continue
    return None


def build_digest():
    today = date.today().isoformat()
    conn = db_module.get_conn()
    try:
        tenant_id = _get_tenant_id(conn)
    finally:
        conn.close()

    cache_k = cache_key("digest", today, tenant_id=tenant_id)
    cached = cache_module.get(cache_k)
    if isinstance(cached, str):
        logger.debug("Cache hit for digest")
        return cached

    games = fetch_all_games()
    dev = fetch_all_dev()
    text = None

    if os.environ.get("LLM_API_KEY"):
        estimated_tokens = 500
        try:
            budget_ok = _check_token_budget(tenant_id, estimated_tokens)
        except Exception:
            budget_ok = False
        if budget_ok:
            # Check semantic cache
            prompt = (
                "Create a concise daily digest for a personal dashboard. "
                "Summarize free games available and notable dev/HN/GitHub items. "
                "Keep under 200 words.\n\n"
                f"Free games: {games}\n\nDev items: {dev}"
            )
            cached_response = _get_semantic_cache(prompt)
            if cached_response:
                logger.info("Semantic cache hit for digest")
                text = cached_response
            else:
                text = _call_llm_with_fallback(prompt, estimated_tokens)
                if text:
                    _set_semantic_cache(prompt, text)
        else:
            text = "Digest skipped: token budget exceeded"

    if not text:
        if not games and not dev:
            return "No new items"
        text = _fallback(games, dev)

    conn = db_module.get_conn()
    try:
        conn.execute(
            """INSERT INTO digests (tenant_id, date, text, created_at) 
               VALUES (?, ?, ?, ?) 
               ON CONFLICT(tenant_id, date) DO UPDATE SET text=excluded.text, created_at=excluded.created_at""",
            (tenant_id, today, text, now_iso()),
        )
        conn.commit()
    finally:
        conn.close()

    cache_module.set(cache_k, text, CACHE_TTL_DIGEST)
    return text


def get_digest():
    today = date.today().isoformat()
    conn = db_module.get_conn()
    try:
        tenant_id = _get_tenant_id(conn)
    finally:
        conn.close()

    cache_k = cache_key("digest", today, tenant_id=tenant_id)
    cached = cache_module.get(cache_k)
    if isinstance(cached, str):
        logger.debug("Cache hit for digest (get_digest)")
        return {"date": today, "text": cached}

    conn = db_module.get_conn()
    try:
        row = conn.execute(
            "SELECT text FROM digests WHERE tenant_id = ? AND date = ?",
            (tenant_id, today),
        ).fetchone()
        if row:
            text = row["text"]
            cache_module.set(cache_k, text, CACHE_TTL_DIGEST)
            return {"date": today, "text": text}
    finally:
        conn.close()
    # build
    text = build_digest()
    return {"date": today, "text": text}
