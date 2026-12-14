from app.config import settings


def test_named_operator_can_sign_in_but_cannot_provision_accounts(client, monkeypatch):
    monkeypatch.setattr(settings, "require_production_config", True)
    monkeypatch.setattr(settings, "admin_token", "fixture-admin-secret-that-exceeds-32-characters")
    credentials = {"login": "demo.operator", "password": "fixture-operator-password"}
    accounts = "/v1/workspace/operators"
    session = "/v1/workspace/operator-session"

    assert client.post(accounts, json=credentials).status_code == 401
    assert client.post(accounts, json=credentials, headers={"X-Admin-Token": settings.admin_token}).status_code == 201
    assert client.post(session, json={**credentials, "password": "fixture-wrong-password"}).status_code == 401
    signed_in = client.post(session, json=credentials)
    assert signed_in.status_code == 200
    operator = {"Authorization": f"Bearer {signed_in.json()['session']}"}
    assert client.get(session, headers=operator).status_code == 200
    assert client.post(accounts, json=credentials, headers=operator).status_code == 401
    assert client.delete(session, headers=operator).status_code == 200
    assert client.get(session, headers=operator).status_code == 401
