import httpx

from app import config
from app.db import SessionLocal
from app.models import Prediction
from app.routers import ops


def test_order_processing_status_uses_persistent_cursor_and_workflow_records(client):
    status = client.get("/v1/order-processing/status").json()
    assert status["total_available"] > 0
    assert status["processed"] == 0
    assert status["remaining"] == status["total_available"]
    assert status["failed"] == 0
    assert status["current_execution"] is None
    assert status["last_batch"]["tiers"] == {"LOW": 0, "MEDIUM": 0, "HIGH": 0}


def test_process_next_calls_wf17_and_prevents_duplicate_running_run(client, monkeypatch):
    calls = []

    def fake_post(url, json, timeout):
        calls.append((url, json, timeout))
        return httpx.Response(200, json={"message": "Workflow started"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(config.settings, "n8n_order_processing_webhook_url", "http://n8n:5678/webhook/autorax-process-orders")
    monkeypatch.setattr("app.routers.ops.httpx.post", fake_post)
    response = client.post("/v1/order-processing/process-next?batch_size=25", headers={"X-Admin-Token": "test-admin"})
    assert response.status_code == 200
    assert response.json()["accepted"] is True
    assert calls == [(config.settings.n8n_order_processing_webhook_url, {"batch_size": 25}, 20)]

    client.put("/v1/workflows/n8n:active", json={
        "execution_id": "n8n:active", "workflow": "WF-17 Persistent CSV order processing",
        "status": "running", "stage": "reading_csv",
    })
    blocked = client.post("/v1/order-processing/process-next", headers={"X-Admin-Token": "test-admin"})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "order_processing_running"
    assert len(calls) == 1


def test_process_next_reports_unconfigured_n8n(client, monkeypatch):
    monkeypatch.setattr(config.settings, "n8n_order_processing_webhook_url", "")
    response = client.post("/v1/order-processing/process-next", headers={"X-Admin-Token": "test-admin"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "n8n_not_configured"


def test_status_summarizes_latest_committed_csv_batch(client, monkeypatch):
    batch = client.get("/v1/sim/next-batch?cursor=incoming_orders&size=3", headers={"X-Admin-Token": "test-admin"}).json()
    assert len(batch["events"]) == 3
    scores = (0.1, 0.5, 0.9)
    with SessionLocal() as db:
        for event, score in zip(batch["events"], scores):
            db.add(Prediction(event_id=event["event_id"], model_version="center-test-model",
                feature_schema_version="1.0.0", predicted_class=int(score > 0.5), risk_score=score, warnings=[]))
        db.commit()
    client.post("/v1/sim/commit?cursor=incoming_orders", headers={"X-Admin-Token": "test-admin"}, json={"batch_token": batch["batch_token"]})

    class TestPredictor:
        @staticmethod
        def tier(score, shipping_mode):
            return "HIGH" if score >= 0.8 else "MEDIUM" if score >= 0.3 else "LOW"

    monkeypatch.setattr(ops, "get_predictor", lambda: TestPredictor())
    client.put("/v1/workflows/n8n:completed", json={
        "execution_id": "n8n:completed", "workflow": "WF-17 Persistent CSV order processing",
        "status": "succeeded", "stage": "batch_processed_3",
    })

    status = client.get("/v1/order-processing/status").json()
    assert status["processed"] == 3
    assert status["remaining"] == status["total_available"] - 3
    assert status["last_batch"]["processed"] == 3
    assert status["last_batch"]["tiers"] == {"LOW": 1, "MEDIUM": 1, "HIGH": 1}
    assert set(status["last_batch"]["event_ids"]) == {event["event_id"] for event in batch["events"]}
