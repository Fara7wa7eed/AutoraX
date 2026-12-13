import json
from pathlib import Path
from datetime import datetime

import httpx
from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal
from app.models import OperationalReview, Outcome, Recommendation, WorkflowExecution
from app.routers import rag
from app import review_sync
from conftest import FEATURES, make_event

ADMIN = {"X-Admin-Token": "test-admin"}
ROOT = "/v1/operational-reviews"


def add_order(client, event_id, decision=None, supplier_id="s-1", supplier_name="Example Supplier"):
    metadata = {"supplier_id": supplier_id, "supplier_name": supplier_name, "order_name": "Industrial equipment"}
    order = client.post("/v1/events", json=make_event(event_id, features=FEATURES, order_metadata=metadata))
    assert order.status_code == 201, order.text
    rec = client.post(f"/v1/events/{event_id}/recommendations", json={
        "risk_summary": "AI suggested rejection.", "evidence_status": "missing",
        "recommended_actions": [{"action": "Reject", "rationale": "Example AI suggestion"}],
    })
    assert rec.status_code == 201, rec.text
    rid = rec.json()["recommendation_id"]
    if decision:
        assert review(client, rid, decision).status_code == 201
    return rid


def review(client, rid, decision):
    return client.post(f"/v1/recommendations/{rid}/reviews",
                      json={"reviewer": "Planner", "decision": decision, "reason": "Verified by reviewer"})


def lookup(client, **filters):
    response = client.post(f"{ROOT}/lookup", headers=ADMIN, json=filters)
    assert response.status_code == 200, response.text
    return response.json()


def sync(client, **filters):
    response = client.post(f"{ROOT}/sync", headers=ADMIN, json=filters)
    assert response.status_code == 200, response.text
    return response.json()


def test_final_decisions_counts_and_reversals(client):
    approved = add_order(client, "ORD-1025", "approved")
    add_order(client, "ORD-1026", "rejected")
    add_order(client, "ORD-1027")
    exact = lookup(client, order_id="ORD-1025")["records"][0]
    assert exact["human_review"]["decision"] == "approved"
    assert exact["ai_assessment"]["recommendations"][0]["action"] == "Reject"
    assert exact["processing_status"] == "analyzed"
    assert exact["latest_outcome"] is None
    assert lookup(client, order_id="ORD-1027")["message"] == "This order does not have a finalized human review decision yet."
    assert lookup(client, order_id="missing")["status"] == "order_not_found"
    supplier = lookup(client, supplier="s-1")
    assert (supplier["reviewed"], supplier["approved"], supplier["rejected"]) == (2, 1, 1)
    assert supplier["suppliers"][0]["rejection_rate"] == 0.5
    add_order(client, "ORD-1028", "rejected", supplier_id="s-2")
    assert lookup(client, supplier="Example Supplier")["status"] == "ambiguous_supplier"
    assert review(client, approved, "rejected").status_code == 201
    assert lookup(client, order_id="ORD-1025")["records"][0]["human_review"]["decision"] == "rejected"


def test_sync_is_idempotent_tracks_results_and_invalidates(client):
    rid = add_order(client, "ORD-01", "approved")
    assert sync(client)["updated"] == 1
    assert sync(client)["updated"] == 0
    assert client.patch("/v1/events/ORD-01/status", json={"status": "failed", "reason": "Review needed"}).status_code == 200
    with SessionLocal() as db:
        db.add(Outcome(event_id="ORD-01", source="real", outcome="delivered_late",
                       closed_at=datetime(2020, 1, 1)))
        db.commit()
    assert sync(client, event_id="ORD-01")["updated"] == 1
    with SessionLocal() as db:
        record = db.get(OperationalReview, "ORD-01").record
        assert record["processing_status"] == "failed"
        assert record["latest_outcome"]["status"] == "delivered_late"
        assert db.scalar(select(func.count()).select_from(OperationalReview)) == 1
        db.get(Recommendation, rid).status = "pending_review"
        db.commit()
    assert lookup(client, order_id="ORD-01")["status"] == "pending"
    assert sync(client)["removed"] == 1


def test_authorization_and_post_commit_retry(client, monkeypatch, tmp_path):
    assert client.post(f"{ROOT}/lookup", json={}).status_code == 401
    assert client.post(f"{ROOT}/sync", json={}).status_code == 401
    assert client.post("/v1/knowledge/operations-chat", json={"message": "Show results"}).status_code == 401
    rid = add_order(client, "ORD-02")
    token = tmp_path / "token.txt"
    token.write_text("x" * 43)
    monkeypatch.setattr(settings, "n8n_operational_token_file", str(token))
    monkeypatch.setattr(settings, "n8n_review_sync_webhook_url", "https://n8n.example/webhook/review")

    def unavailable(url, *, json, **kwargs):
        assert lookup(client, order_id=json["event_id"])["status"] == "finalized"
        raise httpx.ConnectError("Offline")

    monkeypatch.setattr(review_sync.httpx, "post", unavailable)
    assert review(client, rid, "approved").status_code == 201
    with SessionLocal() as db:
        log = db.scalar(select(WorkflowExecution).where(WorkflowExecution.event_id == "ORD-02"))
        assert log.error_code == "n8n_delivery_failed"
    assert sync(client)["updated"] == 1


def test_english_arabic_and_general_chat_use_separate_n8n_routes(client, monkeypatch, tmp_path):
    token = tmp_path / "token.txt"
    token.write_text("x" * 43)
    monkeypatch.setattr(settings, "n8n_operational_token_file", str(token))
    monkeypatch.setattr(settings, "n8n_operational_chat_webhook_url", "https://n8n.example/webhook/operations")
    monkeypatch.setattr(settings, "n8n_knowledge_webhook_url", "https://n8n.example/webhook/general")
    responses = {"Was ORD-02 approved?": "Approved", "هل تمت الموافقة على الطلب؟": "تمت الموافقة", "Shipping policy?": "Policy S6"}

    def mock_n8n(url, *, json, **kwargs):
        question = json["message"]
        if question == "Shipping policy?":
            assert url.endswith("/general")
            assert "headers" not in kwargs
        else:
            assert url.endswith("/operations")
            assert kwargs["headers"]["X-Admin-Token"] == "x" * 43
        return httpx.Response(200, json={"Response": responses[question]}, request=httpx.Request("POST", url))

    monkeypatch.setattr(rag.httpx, "post", mock_n8n)
    for question, answer in responses.items():
        path = "n8n-chat" if question == "Shipping policy?" else "operations-chat"
        assert client.post(f"/v1/knowledge/{path}", headers=ADMIN, json={"message": question}).json() == {"answer": answer}


def test_n8n_workflows_keep_public_agent_unprivileged():
    root = Path(__file__).resolve().parents[2] / "n8n" / "trial" / "workflows"
    sync_flow = json.loads(next(root.glob("AX-07 *.json")).read_text(encoding="utf-8"))
    assert any(n["parameters"].get("authentication") == "headerAuth" for n in sync_flow["nodes"])
    flow = json.loads(next(root.glob("AX-16 *.json")).read_text(encoding="utf-8"))
    urls = [node["parameters"]["url"] for node in flow["nodes"] if "url" in node["parameters"]]
    assert len(urls) == 2
    assert all("/v1/agent-tools/customer" in url for url in urls)
    assert all("AutoraX Backend Admin Header" not in json.dumps(node.get("credentials", {})) for node in flow["nodes"])
    assert any(n["parameters"].get("authentication") == "headerAuth" for n in flow["nodes"])
