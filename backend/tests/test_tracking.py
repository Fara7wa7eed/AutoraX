from conftest import make_event
from app.config import settings

ADMIN = {"X-Admin-Token":"test-admin"}


def test_private_tracking_and_outbox(client,monkeypatch):
    for eid in ("sample-a","sample-b"):
        assert client.post("/v1/events",json=make_event(eid,data_class="operational_input")).status_code==201
    path="/v1/dispatch/orders/sample-a"
    body=dict(stage="Factory", location="Cairo",due="2020-01-01T12:00:00Z",strategy="Monitor",
              message="Factory released the order.",version=0,email="test@example.invalid")
    assert client.put(path,json=body).status_code==401
    saved=client.put(path,json=body,headers=ADMIN)
    assert saved.status_code==200,saved.text
    key={"X-Order-Key":saved.json()["access"]}
    assert client.put(path,json=body,headers=ADMIN).status_code==409
    assert client.get("/v1/customer/order").status_code==401
    data=client.get("/v1/customer/order",headers=key).json()
    assert data["late"] and "email" not in data and data["reference"]=="src-sample-a"
    answer=client.post("/v1/customer/ask",headers=key,json={"question":"Where is my order?"}).json()
    assert "Cairo" in answer["answer"]
    claim="/v1/dispatch/mail/claim"
    reserved=client.post(claim,headers=ADMIN).json()[0]
    assert client.post(claim,headers=ADMIN).json()==[]
    for _ in range(2):
        assert client.post("/v1/dispatch/mail/"+reserved["id"]+"/confirm",headers=ADMIN,
                           json={"claim_token":reserved["claim_token"],"provider_id":"gmail-test-id"}).status_code==200
    monkeypatch.setattr(settings,"autorax_mode","local")
    body.update(stage="Shipping",version=1,message="Out for delivery",due="2090-01-01T12:00:00Z")
    assert client.put(path,json=body,headers=ADMIN).json()["mail"]=="preview"
    assert client.post(claim,headers=ADMIN).json()==[]
    updated = client.get("/v1/customer/order",headers=key).json()
    assert len(updated["messages"]) == 2
    assert updated["late"]
    assert updated["promised_at"] == "2020-01-01T12:00:00+00:00"
    assert updated["due"] == "2090-01-01T12:00:00+00:00"
    assert client.post(path+"/key",headers=ADMIN).status_code==200
    assert client.get("/v1/customer/order",headers=key).status_code==401

def test_operational_priority_uses_commitment_instead_of_estimate_or_model():
    from datetime import datetime, timedelta, timezone
    from app.operational_priority import classify, provenance

    at = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    row = {"stage":"Storage in","due":(at+timedelta(days=2)).isoformat(),
           "promised_at":(at-timedelta(hours=5)).isoformat(),"promise_source":"earliest_notice"}
    assert classify(row, at)[0] == "HIGH"
    assert classify(row, at-timedelta(hours=4))[0] == "MEDIUM"
    assert classify(row, at-timedelta(hours=8))[0] == "LOW"
    assert classify({**row,"stage":"Delivered"}, at)[0] == "LOW"
    assert provenance(row) == {"source":"earliest_notice","confidence":"inferred","independently_verified":False}

def test_agent_tools_enforce_order_scope_and_revocation(client, monkeypatch):
    from app.agent_tools import issue
    from app.tracking import digest

    monkeypatch.setattr(settings, "n8n_agent_secret", "test-secret-" + "x" * 32)
    for eid in ("agent-a", "agent-b"):
        assert client.post("/v1/events", json=make_event(eid, data_class="operational_input")).status_code == 201
        response = client.put(f"/v1/dispatch/orders/{eid}", headers=ADMIN,
            json=dict(stage="Factory", location=eid, due="2030-01-01T00:00:00Z",
                      strategy="Monitor", message=f"Update for {eid}", version=0, email="private@example.invalid"))
        assert response.status_code == 200
        if eid == "agent-a":
            key = response.json()["access"]
    token = issue(digest(key), "customer")
    assert client.get("/v1/agent-tools/customer").status_code == 401
    auth = {"X-Agent-Scope": token}
    data = client.get("/v1/agent-tools/customer?event_id=agent-b", headers=auth).json()
    assert data["location"] == "agent-a"
    assert "strategy" not in data and "email" not in data
    assert client.get("/v1/agent-tools/operator", headers=auth).status_code == 401
    assert client.get("/v1/agent-tools/customer", headers={"X-Agent-Scope": token+"x"}).status_code == 401
    assert client.post("/v1/dispatch/orders/agent-a/key", headers=ADMIN).status_code == 200
    assert client.get("/v1/agent-tools/customer", headers=auth).status_code == 404

def test_source_checkpoint_updates_customer_once(client, monkeypatch):
    from app.agent_tools import issue

    monkeypatch.setattr(settings, "n8n_agent_secret", "source-test-" + "x" * 32)
    event = "source-order"
    assert client.post("/v1/events", json=make_event(event,data_class="operational_input")).status_code == 201
    first = client.put(f"/v1/dispatch/orders/{event}",headers=ADMIN,json=dict(
        stage="Factory",location="Factory A",due="2020-01-01T00:00:00Z",strategy="Monitor",message="First",version=0))
    assert first.status_code == 200
    headers = {"X-Order-Key":first.json()["access"]}
    scan = dict(source="warehouse",external_id="wh-1",event_id=event,occurred_at="2025-01-01T00:00:00Z",
                stage="Storage in",location="Warehouse A",estimated_delivery="2090-01-01T00:00:00Z",inventory_units=3)
    path = "/v1/dispatch/source-movements"
    assert client.post(path,json=scan).status_code == 401
    assert client.post(path,json=scan,headers=ADMIN).json()["status"] == "accepted"
    assert client.post(path,json=scan,headers=ADMIN).json()["status"] == "duplicate"
    assert client.post(path,json={**scan,"location":"Different"},headers=ADMIN).status_code == 409
    assert client.post(path,json={**scan,"external_id":"stale","occurred_at":"2024-01-01T00:00:00Z"},headers=ADMIN).status_code == 409
    data = client.get("/v1/customer/order",headers=headers).json()
    assert data["late"] and data["location"]=="Warehouse A" and len(data["messages"])==2
    evidence = client.get("/v1/agent-tools/operator",headers={"X-Agent-Scope":issue(event,"operator")}).json()
    assert evidence["source_records"][0]["inventory_units"]==3


def test_mail_claim_expiry_and_retry_require_reconciliation(client, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app import customer_mail

    at = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(customer_mail, "utc_stamp", lambda: at)
    assert client.post("/v1/events", json=make_event("mail-case", data_class="operational_input")).status_code == 201
    assert client.put("/v1/dispatch/orders/mail-case", headers=ADMIN, json=dict(
        stage="Factory", location="Hub", due="2030-01-01T00:00:00Z", strategy="Monitor",
        message="First", version=0, email="customer@example.invalid")).status_code == 200

    base = "/v1/dispatch/mail"
    reserved = client.post(base+"/claim", headers=ADMIN).json()[0]
    path = base+"/"+reserved["id"]
    assert client.get(base+"/reconciliation").status_code == 401
    at += timedelta(minutes=6)
    assert client.post(base+"/claim", headers=ADMIN).json() == []
    row = client.get(base+"/reconciliation", headers=ADMIN).json()["items"][0]
    assert row["state"] == "reconcile"
    assert "recipient" not in row and "mail_claim_token" not in row

    for attempt in range(1, customer_mail.MAX_ATTEMPTS):
        retry = client.post(path+"/reconcile", headers=ADMIN,
            json={"disposition":"confirmed_unsent","evidence":"Checked provider and confirmed the send was rejected."})
        assert retry.json()["status"] == "pending"
        assert client.post(base+"/claim", headers=ADMIN).json() == []
        at += timedelta(minutes=6)
        current = client.post(base+"/claim", headers=ADMIN).json()[0]
        assert current["claim_token"] != reserved["claim_token"]
        assert client.post(path+"/confirm", headers=ADMIN,
            json={"claim_token":reserved["claim_token"],"provider_id":"stale-receipt"}).status_code == 409
        assert client.post(path+"/uncertain", headers=ADMIN,
            json={"claim_token":current["claim_token"]}).json()["status"] == "reconcile"
        reserved = current

    exhausted = client.post(path+"/reconcile", headers=ADMIN,
        json={"disposition":"confirmed_unsent","evidence":"Provider definitively rejected the last attempt."})
    assert exhausted.json()["status"] == "dead_letter"
    assert client.post(base+"/claim", headers=ADMIN).json() == []
