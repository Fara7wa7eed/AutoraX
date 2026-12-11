from base64 import b64encode

from app.config import settings
from conftest import make_event


def test_workspace_blocks_unauthenticated_records_and_mutations(client, monkeypatch):
    assert client.post("/v1/events", json=make_event("protected-shipment")).status_code == 201
    password = "operator-secret-" + "a" * 32
    admin = "internal-service-" + "b" * 32
    monkeypatch.setattr(settings, "workspace_password", password)
    monkeypatch.setattr(settings, "admin_token", admin)
    auth = {"Authorization": "Basic " + b64encode(("operator:" + password).encode()).decode()}
    assert client.get("/health").status_code == 200
    assert client.get("/v1/events").status_code == 401
    assert client.get("/v1/recovery/shipments/example/timeline").status_code == 401
    assert client.post("/v1/shipments/analyze", json={}).status_code == 401
    assert client.get("/v1/events", headers={"X-Admin-Token": "change-me"}).status_code == 401
    assert client.get("/v1/events", headers=auth).status_code == 200
    assert client.post("/v1/recovery/reviewers", headers=auth, json={"reviewer_id":"x","region":"*"}).status_code == 401
    assert client.get("/v1/events", headers={"X-Admin-Token": admin}).status_code == 200
    assert client.get("/v1/events/protected-shipment").status_code == 401
    assert client.get("/v1/events/protected-shipment", headers=auth).status_code == 200
    cross_origin = {**auth, "Origin": "https://untrusted.example", "Sec-Fetch-Site": "cross-site"}
    assert client.post("/v1/events", headers=cross_origin, json=make_event("untrusted")).status_code == 403
    assert client.get("/v1/events/untrusted", headers=auth).status_code == 404
