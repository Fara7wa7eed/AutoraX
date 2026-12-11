"""LD-7 outcomes, monitoring summary, and the replay -> predict -> recommend -> alert pipeline."""
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Alert, Prediction, Recommendation, WorkflowExecution
from app.routers import ops
from conftest import FEATURES, make_event


def scored(client, event_id, mode):
    ev = make_event(event_id, features={**FEATURES, "shipping_mode": mode})
    assert client.post("/v1/events", json=ev).status_code == 201
    out = client.post("/v1/predict/late-delivery", json={"features": ev["features"]}).json()
    pred = {"event_id": event_id, "predicted_class": out["predicted_class"], "risk_score": out["risk_score"],
            "model_version": out["model_version"], "feature_schema_version": out["feature_schema_version"]}
    assert client.post(f"/v1/events/{event_id}/predictions", json=pred).status_code == 201
    return out["tier"]


def test_replay_outcome_is_derived_from_label_and_idempotent(client):
    assert scored(client, "hi-1", "First Class") == "HIGH"
    r = client.post("/v1/outcomes", json={"event_id": "hi-1", "source": "replay"})
    assert r.status_code == 201
    body = r.json()
    assert body["outcome"] == "delivered_late" and "not a real delivery result" in body["note"]
    assert client.post("/v1/outcomes", json={"event_id": "hi-1", "source": "replay"}).status_code == 200
    clash = client.post("/v1/outcomes", json={"event_id": "hi-1", "source": "real", "outcome": "cancelled"})
    assert clash.status_code == 409 and clash.json()["error"]["code"] == "outcome_exists"
    assert client.get("/v1/events/hi-1/outcome").json()["outcome_id"] == body["outcome_id"]


def test_outcome_rules(client):
    assert scored(client, "hi-2", "First Class") == "HIGH"
    wrong = client.post("/v1/outcomes", json={"event_id": "hi-2", "source": "replay", "outcome": "cancelled"})
    assert wrong.json()["error"]["code"] == "replay_outcome_mismatch"
    need = client.post("/v1/outcomes", json={"event_id": "hi-2", "source": "real"})
    assert need.json()["error"]["code"] == "outcome_required"
    assert client.post("/v1/outcomes", json={"event_id": "hi-2", "source": "real",
                                             "outcome": "unresolved"}).status_code == 201
    assert scored(client, "std-1", "Standard Class") != "HIGH"
    low = client.post("/v1/outcomes", json={"event_id": "std-1", "source": "replay"})
    assert low.status_code == 409 and low.json()["error"]["code"] == "not_high_tier"
    assert client.post("/v1/outcomes", json={"event_id": "nope", "source": "replay"}).status_code == 404
    assert client.get("/v1/events/std-1/outcome").status_code == 404


def test_pipeline_runs_batch_end_to_end_then_next(client):
    r = client.post("/v1/pipeline/run-batch?size=10", headers={"X-Admin-Token": "test-admin"})
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["position"] == 10 and s["processed"] + s["quarantined"] == 10
    assert sum(s["tiers"].values()) == s["processed"]
    assert s["recommendations"] + s["manual_review"] == s["tiers"]["HIGH"]
    assert s["alerts_queued"] == s["recommendations"]
    assert len(s["alerted_event_ids"]) == s["alerts_queued"]
    with SessionLocal() as db:
        assert db.get(WorkflowExecution, s["execution_id"]).status == "succeeded"
        assert db.scalar(select(func.count()).select_from(Recommendation)) == s["recommendations"]
    assert client.post("/v1/pipeline/run-batch?size=10", headers={"X-Admin-Token": "test-admin"}).json()["position"] == 20


def test_pipeline_crash_retries_same_batch_without_duplicates(client, monkeypatch):
    real, calls = ops.create_alert, {"n": 0}

    def flaky(*a, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ops.ApiError(503, "notify_down", "simulated outage")
        return real(*a, **kw)

    monkeypatch.setattr(ops, "create_alert", flaky)
    first = client.post("/v1/pipeline/run-batch?size=40&cursor=crash", headers={"X-Admin-Token": "test-admin"})
    assert first.status_code == 502, first.text  # the fixture batch holds HIGH orders
    assert first.json()["error"]["details"]["cause"] == "notify_down"
    again = client.post("/v1/pipeline/run-batch?size=40&cursor=crash", headers={"X-Admin-Token": "test-admin"}).json()
    assert again["position"] == 40
    with SessionLocal() as db:
        preds = db.scalar(select(func.count()).select_from(Prediction))
        recs = db.scalar(select(func.count()).select_from(Recommendation))
        alerts = db.scalar(select(func.count()).select_from(Alert))
    assert preds == again["processed"] and recs == again["recommendations"] and alerts == recs


def test_monitoring_summary(client):
    client.post("/v1/pipeline/run-batch?size=20", headers={"X-Admin-Token": "test-admin"})
    m = client.get("/v1/monitoring/summary").json()
    assert m["data_mode"] == "synthetic_test"
    assert sum(t["predicted"] for t in m["late_rate_by_tier"].values()) == \
        sum(t["predicted"] for t in m["late_rate_by_mode"].values()) == 20 - m["events_by_status"].get("quarantined", 0)
    assert "target_late_delivery" not in str(m)
    assert sum(sum(v.values()) for v in m["tier_by_mode"].values()) == sum(t["predicted"] for t in m["late_rate_by_tier"].values())
    assert "alert_limit_per_day" not in m and "alerts_today" not in m


def test_dashboard_read_models(client):
    s = client.post("/v1/pipeline/run-batch?size=20", headers={"X-Admin-Token": "test-admin"}).json()
    q = client.get("/v1/risk-queue").json()
    assert q["total"] == s["processed"] and "target_late_delivery" not in str(q)
    tiers = [i["tier"] for i in q["items"]]
    assert tiers == sorted(tiers, key=["HIGH", "MEDIUM", "LOW"].index)
    high = client.get("/v1/risk-queue?tier=HIGH").json()
    assert high["total"] == s["tiers"]["HIGH"]
    assert all(i["recommendation_status"] == "pending_review" and i["alerted"] for i in high["items"]
               if "manual review" not in (i["status_reason"] or ""))
    pending = client.get("/v1/recommendations?status=pending_review").json()
    assert len(pending) == s["recommendations"]
    analyzed = client.get("/v1/events?status=analyzed").json()
    assert analyzed["total"] == s["recommendations"]
    assert client.get("/v1/models/evaluation").json()["test"]["overall@0.5"]["roc_auc"] > 0.5
    alt = client.post("/v1/chat/alternates", json={"product_id": "P1"}).json()
    assert [x["role"] for x in alt["suppliers"]] == ["primary", "alternate"] and alt["data_mode"] == "simulation"
    assert client.post("/v1/chat/alternates", json={"product_id": "NOPE"}).status_code == 404


def test_risk_queue_reports_latest_alert_status_and_blocks_quarantined_recommendations(client):
    from datetime import timedelta
    ev = make_event("q-alert-1", features={**FEATURES, "shipping_mode": "First Class"})
    assert client.post("/v1/events", json=ev).status_code == 201
    out = client.post("/v1/predict/late-delivery", json={"features": ev["features"]}).json()
    assert client.post("/v1/events/q-alert-1/predictions", json={
        "event_id": "q-alert-1", "predicted_class": out["predicted_class"], "risk_score": out["risk_score"],
        "model_version": out["model_version"], "feature_schema_version": out["feature_schema_version"]
    }).status_code == 201
    with SessionLocal() as db:
        now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        db.add(Alert(alert_id="a-old", event_id="q-alert-1", channel="telegram",
                     idempotency_key="tg:q-alert-1:0", status="delivered", created_at=now - timedelta(hours=2), sent_at=now))
        db.add(Alert(alert_id="a-new", event_id="q-alert-1", channel="telegram",
                     idempotency_key="tg:q-alert-1:1", status="sending", created_at=now - timedelta(minutes=1), sent_at=now))
        db.commit()
    item = next(x for x in client.get("/v1/risk-queue?tier=HIGH").json()["items"] if x["event_id"] == "q-alert-1")
    assert item["alert_status"] == "sending"

    client.patch("/v1/events/q-alert-1/status", json={"status": "quarantined", "reason": "manual review"})
    r = client.post("/v1/events/q-alert-1/recommendations", json={
        "evidence_status": "missing", "risk_summary": "Should be blocked."
    })
    assert r.status_code == 409 and r.json()["error"]["code"] == "event_quarantined"
