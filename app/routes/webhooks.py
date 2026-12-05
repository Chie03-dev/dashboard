
import hashlib
import hmac
import json
import logging
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel

from app.auth import get_current_tenant
from app.logging_conf import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


class GitHubWebhookPayload(BaseModel):
    action: str | None = None
    repository: dict | None = None
    sender: dict | None = None
    notification: dict | None = None


class EpicWebhookPayload(BaseModel):
    eventType: str | None = None
    catalogNs: dict | None = None
    offerId: str | None = None
    promotion: dict | None = None


def _verify_github_signature(body: bytes, signature: str | None, secret: str) -> bool:
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    sig = signature.replace("sha256=", "") if signature.startswith("sha256=") else signature
    return hmac.compare_digest(expected, sig)


def _verify_epic_signature(body: bytes, signature: str | None, secret: str) -> bool:
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


@router.post("/github")
async def github_webhook(
    request: Request,
    x_github_event: str | None = Header(None),
    x_github_delivery: str | None = Header(None),
    x_hub_signature_256: str | None = Header(None),
    tenant_id: str = Depends(get_current_tenant),
):
    """
    GitHub webhook endpoint.
    Events: push, pull_request, issues, release, repository, notification
    """
    body = await request.body()

    secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
    if secret and not _verify_github_signature(body, x_hub_signature_256, secret):
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        payload = {}

    logger.info(
        "GitHub webhook received",
        event=x_github_event,
        delivery=x_github_delivery,
        tenant_id=tenant_id,
    )

    event_type = x_github_event or "unknown"

    if event_type == "push":
        repo = payload.get("repository")
        if repo:
            logger.info("Push to repo", repo=repo.get("full_name"), tenant_id=tenant_id)
    elif event_type == "release":
        pass

    return {"status": "received", "event": event_type}


@router.post("/epic")
async def epic_webhook(
    request: Request,
    x_epic_signature: str | None = Header(None),
    tenant_id: str = Depends(get_current_tenant),
):
    body = await request.body()

    secret = os.environ.get("EPIC_WEBHOOK_SECRET", "")
    if secret and not _verify_epic_signature(body, x_epic_signature, secret):
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        payload = {}

    logger.info(
        "Epic webhook received",
        event=payload.get("eventType"),
        tenant_id=tenant_id,
    )

    return {"status": "received", "event": payload.get("eventType")}


@router.post("/generic")
async def generic_webhook(
    request: Request,
    source: str | None = Query(None),
    tenant_id: str = Depends(get_current_tenant),
):
    body = await request.body()
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        payload = {}

    logger.info(
        "Generic webhook received",
        source=source,
        tenant_id=tenant_id,
    )

    return {"status": "received", "source": source}
