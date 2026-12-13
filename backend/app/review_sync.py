"""Notify n8n after commit. Its scheduled reconciliation covers missed deliveries."""
from pathlib import Path

import httpx

from .config import settings
from .automation_budget import reserve
from .db import SessionLocal
from .models import WorkflowExecution, new_id, utcnow


def operational_headers() -> dict[str, str]:
    if settings.n8n_webhook_token:
        return {"X-AutoraX-Webhook-Token": settings.n8n_webhook_token}
    token = Path(settings.n8n_operational_token_file).read_text(encoding="utf-8").strip()
    if len(token) < 32:
        raise ValueError("An operational webhook credential is required.")
    return {"X-Admin-Token": token}


def notify_review_sync(event_id: str) -> None:
    url = settings.n8n_review_sync_webhook_url.strip()
    if not url:
        return
    try:
        headers = operational_headers()
        if not reserve(2):
            raise ValueError("Trial budget unavailable")
        response = httpx.post(url, json={"event_id": event_id}, headers=headers, timeout=5)
        response.raise_for_status()
    except (OSError, ValueError, httpx.HTTPError):
        with SessionLocal() as db:
            db.add(WorkflowExecution(execution_id=f"review-sync:{new_id()}",
                workflow="WF-20 Review Decisions & Operational RAG Sync", event_id=event_id,
                status="failed", stage="review_webhook_delivery", error_code="n8n_delivery_failed",
                finished_at=utcnow()))
            db.commit()
