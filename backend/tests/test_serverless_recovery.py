from app import notification_dispatch
from app.config import settings


def test_recovery_dispatches_only_with_a_configured_credential(client, monkeypatch):
    started = []
    monkeypatch.setattr(notification_dispatch, "dispatch_due", lambda: started.append(True))
    monkeypatch.setattr(settings, "require_production_config", True)
    monkeypatch.setattr(settings, "admin_token", "test-admin-" + "a" * 32)
    monkeypatch.setenv("CRON_SECRET", "test-cron-" + "b" * 32)
    route = "/internal/recover-pending"
    assert client.get(route).status_code == 401
    assert client.get(route, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert started == []
    assert client.get(route, headers={"Authorization": "Bearer test-cron-" + "b" * 32}).json() == {"status": "checked"}
    assert client.get(route, headers={"X-Admin-Token": settings.admin_token}).status_code == 200
    assert started == [True, True]
