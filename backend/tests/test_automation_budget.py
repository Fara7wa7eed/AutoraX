from datetime import datetime, timedelta, timezone

from app import automation_budget
from app.config import settings
from app.db import SessionLocal


def test_reconciliation_reservations_and_exhaustion(client, monkeypatch):
    monkeypatch.setattr(settings, "require_production_config", True)
    monkeypatch.setattr(settings, "admin_token", "fixture-budget-admin-secret-over-32-characters")
    assert not automation_budget.reserve(2)

    headers = {"X-Admin-Token": settings.admin_token}
    expiry = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    snapshot = {"expires_at": expiry, "operations": 590, "testing": 100, "emergency": 0,
                "scheduled_remaining": 8}
    url = "/v1/automation/trial-budget"
    assert client.put(url, json=snapshot).status_code == 401
    assert client.put(url, headers=headers, json=snapshot).status_code == 200
    assert automation_budget.reserve(2)
    assert not automation_budget.reserve(1)
    with SessionLocal() as db:
        assert automation_budget.report(db)["reserved"] == 2

    snapshot.update(operations=592, reconciled_reservations=2)
    result = client.put(url, headers=headers, json=snapshot)
    assert result.status_code == 200
    assert result.json()["reserved"] == 0
    assert result.json()["confirmed_used"] == 692
    assert not automation_budget.reserve(1)

    snapshot.update(reconciled_reservations=0, operations=589)
    assert client.put(url, headers=headers, json=snapshot).status_code == 409
