from pathlib import Path
ADMIN = {"X-Admin-Token": "test-admin"}


def test_replay_batches_are_stable_until_committed(client):
    b1 = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 10}).json()
    assert len(b1["events"]) == 10 and b1["total_rows"] == 40 and not b1["exhausted"]
    assert all(e["data_class"] == "synthetic_test" for e in b1["events"])
    # Original row 5 was removed, so cleaned index 4 maps to original row 6.
    ids = [e["event_id"] for e in b1["events"]]
    assert ids[:5] == ["synthetic:row:000001", "synthetic:row:000002", "synthetic:row:000003",
                       "synthetic:row:000004", "synthetic:row:000006"]

    # Simulated crash: no commit -> same batch, same IDs, no duplicate rows.
    b1_again = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 10}).json()
    assert b1_again["batch_token"] == b1["batch_token"]
    assert [e["event_id"] for e in b1_again["events"]] == [e["event_id"] for e in b1["events"]]
    assert client.get("/v1/events").json()["total"] == 10

    state = client.post("/v1/sim/commit", headers={"X-Admin-Token": "test-admin"}, json={"batch_token": b1["batch_token"]}).json()
    assert state["position"] == 10 and state["pending_batch_token"] is None
    # Repeated commit is a no-op.
    assert client.post("/v1/sim/commit", headers={"X-Admin-Token": "test-admin"}, json={"batch_token": b1["batch_token"]}).json()["position"] == 10

    b2 = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 10}).json()
    assert {e["event_id"] for e in b2["events"]}.isdisjoint({e["event_id"] for e in b1["events"]})


def test_stale_token_rejected(client):
    client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 5})
    r = client.post("/v1/sim/commit", headers={"X-Admin-Token": "test-admin"}, json={"batch_token": "not-the-token"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "stale_batch_token"


def test_replay_runs_to_exhaustion_and_quarantines_bad_rows(client):
    seen = []
    while True:
        b = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 15}).json()
        if b["exhausted"]:
            break
        seen += b["events"]
        client.post("/v1/sim/commit", headers={"X-Admin-Token": "test-admin"}, json={"batch_token": b["batch_token"]})
    assert len(seen) == 40 and len({e["event_id"] for e in seen}) == 40
    quarantined = [e for e in seen if e["status"] == "quarantined"]
    assert len(quarantined) == 1 and "shipping_mode" in quarantined[0]["status_reason"]
    assert all("target_late_delivery" not in e["features"] for e in seen)


def test_reset_requires_admin_and_replays_same_ids(client):
    b = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 3}).json()
    client.post("/v1/sim/commit", headers={"X-Admin-Token": "test-admin"}, json={"batch_token": b["batch_token"]})
    assert client.post("/v1/sim/reset").status_code == 401
    assert client.post("/v1/sim/reset", headers=ADMIN).json()["position"] == 0
    again = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 3}).json()
    assert [e["event_id"] for e in again["events"]] == [e["event_id"] for e in b["events"]]
    assert client.get("/v1/events").json()["total"] == 3


def test_independent_cursors(client):
    a = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 2, "cursor": "a"}).json()
    b = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 2, "cursor": "b"}).json()
    assert a["batch_token"] != b["batch_token"]
    assert [e["event_id"] for e in a["events"]] == [e["event_id"] for e in b["events"]]


def test_alert_idempotency(client):
    ev = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"size": 1}).json()["events"][0]["event_id"]
    body = {"event_id": ev, "channel": "telegram", "idempotency_key": f"{ev}:high-risk"}
    r1 = client.post("/v1/alerts", json=body)
    r2 = client.post("/v1/alerts", json=body)
    assert r1.status_code == 201 and r1.json()["duplicate"] is False
    assert r2.status_code == 200 and r2.json()["duplicate"] is True
    assert r1.json()["alert_id"] == r2.json()["alert_id"]
    assert client.get("/v1/alerts/pending").status_code == 401
    pending = client.get("/v1/alerts/pending", headers=ADMIN).json()["items"]
    assert len(pending) == 1 and pending[0]["alert_id"] == r1.json()["alert_id"]
    delivered = client.post("/v1/alerts/delivered", headers=ADMIN,
                            json={"alert_ids": [r1.json()["alert_id"]]}).json()
    assert delivered["delivered"] == 0
    assert client.get("/v1/alerts/pending", headers=ADMIN).json()["items"][0]["alert_id"] == r1.json()["alert_id"]
    assert client.post("/v1/alerts", json={**body, "idempotency_key": "x", "event_id": "nope"}).status_code == 422


def test_workflow_execution_upsert(client):
    body = {"execution_id": "n8n-101", "workflow": "wf1_risk_monitor", "status": "running", "stage": "predict"}
    assert client.put("/v1/workflows/n8n-101", json=body).status_code == 200
    done = client.put("/v1/workflows/n8n-101", json={**body, "status": "succeeded", "stage": "log"}).json()
    assert done["status"] == "succeeded"
    assert client.get("/v1/workflows/n8n-101").json()["stage"] == "log"
    assert client.get("/v1/workflows/missing").status_code == 404


def test_incoming_order_cursor_is_idempotent_and_accepts_appended_rows(client, tmp_path, monkeypatch):
    from app.config import settings
    from app import replay
    fixture = Path(__file__).resolve().parents[2] / "data" / "samples" / "dataco_fixture.csv"
    lines = fixture.read_text(encoding="utf-8-sig").splitlines()
    source = tmp_path / "incoming.csv"
    source.write_text("\n".join([*lines[:3], ""]), encoding="utf-8")
    monkeypatch.setattr(settings, "replay_csv", str(source))
    replay._load.cache_clear()
    first = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"cursor":"incoming_orders", "size":2}).json()
    duplicate = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"cursor":"incoming_orders", "size":2}).json()
    assert first["batch_token"] == duplicate["batch_token"]
    assert [x["event_id"] for x in first["events"]] == [x["event_id"] for x in duplicate["events"]]
    assert client.post("/v1/sim/commit", headers={"X-Admin-Token": "test-admin"}, params={"cursor":"incoming_orders"},
        json={"batch_token":first["batch_token"]}).status_code == 200

    source.write_text("\n".join([*lines[:4], ""]), encoding="utf-8")
    appended = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"cursor":"incoming_orders", "size":2}).json()
    assert appended["position"] == 2 and appended["total_rows"] == 3
    assert len(appended["events"]) == 1
    assert appended["events"][0]["event_id"] not in {x["event_id"] for x in first["events"]}
    assert client.post("/v1/sim/commit", headers={"X-Admin-Token": "test-admin"}, params={"cursor":"incoming_orders"},
        json={"batch_token":appended["batch_token"]}).status_code == 200

    # A file edit that also increases length is not mistaken for safe append-only growth.
    edited = source.read_text(encoding="utf-8").replace("Cleats", "Changed", 1) + lines[3] + "\n"
    source.write_text(edited, encoding="utf-8")
    assert client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"cursor":"incoming_orders", "size":2}).status_code == 409

    # Resetting after an edit updates dataset_size too, so subsequent append-only growth succeeds.
    assert client.post("/v1/sim/reset", params={"cursor": "incoming_orders"}, headers=ADMIN).status_code == 200
    restarted = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"cursor": "incoming_orders", "size": 2})
    assert restarted.status_code == 200
    b = restarted.json()
    assert b["events"][0]["event_id"] != first["events"][0]["event_id"]
    assert b["events"][1]["event_id"] == first["events"][1]["event_id"]
    original = client.get(f"/v1/events/{first['events'][0]['event_id']}").json()
    assert original["event"]["features"]["category_name"] == "Cleats"
    assert client.post("/v1/sim/commit", headers={"X-Admin-Token": "test-admin"}, params={"cursor": "incoming_orders"},
                       json={"batch_token": b["batch_token"]}).status_code == 200
    source.write_text(edited + lines[4] + "\n", encoding="utf-8")
    after_reset_append = client.get("/v1/sim/next-batch", headers={"X-Admin-Token": "test-admin"}, params={"cursor": "incoming_orders", "size": 2}).json()
    assert after_reset_append["position"] == 2 and after_reset_append["total_rows"] == 5
    replay._load.cache_clear()
