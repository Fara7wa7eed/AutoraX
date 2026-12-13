from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select

from app import notification_dispatch
from app.automation_budget import TrialSnapshot, reconcile, report
from app.config import settings
from app.db import SessionLocal
from app.models import Alert
from conftest import make_event


def test_pending_dispatch_is_leased_and_budget_pause_preserves_alert(client, monkeypatch):
    event = make_event("notice-to-dispatch")
    assert client.post("/v1/events", json=event).status_code == 201
    monkeypatch.setattr(settings, "require_production_config", True)
    monkeypatch.setattr(settings, "n8n_webhook_token", "test-dispatch-token")
    monkeypatch.setattr(settings, "n8n_telegram_dispatch_webhook_url", "https://example.invalid/telegram")
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs))
        raise httpx.ReadTimeout("response unavailable")

    monkeypatch.setattr(notification_dispatch.httpx, "post", post)
    notification_dispatch.dispatch_due()
    assert calls == []
    with SessionLocal.begin() as db:
        db.add(Alert(event_id=event["event_id"], channel="telegram", idempotency_key="queued-alert-test"))

    notification_dispatch.dispatch_due()
    assert calls == []
    with SessionLocal() as db:
        reconcile(db, TrialSnapshot(expires_at=datetime.now(timezone.utc) + timedelta(days=1),
                                    operations=0, testing=0, emergency=0, scheduled_remaining=4))
    notification_dispatch.dispatch_due()
    notification_dispatch.dispatch_due()
    assert len(calls) == 1
    assert calls[0][1]["headers"] == {"X-AutoraX-Webhook-Token": "test-dispatch-token"}
    with SessionLocal() as db:
        assert report(db)["reserved"] == 2
        assert db.scalar(select(Alert.status).where(Alert.event_id == event["event_id"])) == "pending"
