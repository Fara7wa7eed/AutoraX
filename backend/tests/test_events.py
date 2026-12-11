import json
import pathlib

from conftest import FEATURES, make_event

HANDOFF = pathlib.Path(__file__).resolve().parents[2] / "data" / "person1_handoff"


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json()["status"] == "ready"


def test_readiness_reports_scoring_outage(client, monkeypatch):
    def unavailable():
        raise RuntimeError("private model path")

    monkeypatch.setattr("app.main.get_predictor", unavailable)
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "model_unavailable"
    assert "private model path" not in response.text
    assert client.get("/health").status_code == 200


def test_create_event_is_idempotent(client):
    r1 = client.post("/v1/events", json=make_event())
    assert r1.status_code == 201 and r1.json()["created"] is True
    r2 = client.post("/v1/events", json=make_event())
    assert r2.status_code == 200 and r2.json()["created"] is False
    assert r1.json()["payload_hash"] == r2.json()["payload_hash"]
    assert client.get("/v1/events").json()["total"] == 1


def test_same_id_different_payload_conflicts(client):
    client.post("/v1/events", json=make_event())
    r = client.post("/v1/events", json=make_event(features={**FEATURES, "shipping_mode": "First Class"}))
    assert r.status_code == 409 and r.json()["error"]["code"] == "event_payload_mismatch"


def test_person1_example_payload_is_accepted(client):
    example = json.loads((HANDOFF / "10_Example_Event_Payload.json").read_text(encoding="utf-8"))
    r = client.post("/v1/events", json=example)
    assert r.status_code == 201, r.json()
    ev = client.get(f"/v1/events/{example['event_id']}").json()["event"]
    assert ev["data_class"] == "real_historical_benchmark" and ev["schema_version"] == "1.1.0"


def test_features_must_match_contract(client):
    bad = [{**FEATURES, "order_month": 13}, {**FEATURES, "extra_col": 1}, {**FEATURES, "item_quantity": "1"},
           {k: v for k, v in FEATURES.items() if k != "shipping_mode"}]
    for i, feats in enumerate(bad):
        r = client.post("/v1/events", json=make_event(f"bad-{i}", features=feats))
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_features", feats


def test_same_source_record_under_new_id_conflicts(client):
    client.post("/v1/events", json=make_event())
    r = client.post("/v1/events", json=make_event("manual-2", source_record_id="src-manual-1"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "source_record_conflict"


def test_validation_errors_use_error_shape(client):
    r = client.post("/v1/events", json=make_event(data_class="live", features={}))
    body = r.json()
    assert r.status_code == 422 and body["error"]["code"] == "validation_error"
    assert {tuple(d["loc"])[-1] for d in body["error"]["details"]} >= {"data_class", "features"}
    assert client.post("/v1/events", json=make_event(event_type="other")).status_code == 422
    assert client.post("/v1/events", json=make_event(unknown_field=1)).status_code == 422
    assert client.post("/v1/events", json=make_event(event_id="bad id!")).status_code == 422


def test_target_never_exposed(client):
    client.post("/v1/events", json=make_event())
    ev = client.get("/v1/events/manual-1").json()["event"]
    assert "target_late_delivery" not in ev and "target_late_delivery" not in ev["features"]


def test_missing_event_404(client):
    r = client.get("/v1/events/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "event_not_found"


def _prediction(event_id="manual-1", version="baseline-0.1"):
    return {"event_id": event_id, "predicted_class": 1, "risk_score": 0.73, "model_version": version,
            "feature_schema_version": "v1", "warnings": []}


def test_prediction_flow_and_retry(client):
    client.post("/v1/events", json=make_event())
    r1 = client.post("/v1/events/manual-1/predictions", json=_prediction())
    assert r1.status_code == 201
    r2 = client.post("/v1/events/manual-1/predictions", json=_prediction())
    assert r2.status_code == 200 and r2.json()["prediction_id"] == r1.json()["prediction_id"]
    detail = client.get("/v1/events/manual-1").json()
    assert detail["event"]["status"] == "predicted" and len(detail["predictions"]) == 1


def test_prediction_accepts_person1_field_names(client):
    client.post("/v1/events", json=make_event())
    body = {"event_id": "manual-1", "model_name": "autorax_late_delivery_baseline", "model_version": "1.0.0",
            "prediction": 0, "risk_score": 0.12, "threshold": 0.5, "feature_schema_version": "1.0.0-provisional",
            "created_at": "2026-10-21T00:00:00Z"}
    r = client.post("/v1/events/manual-1/predictions", json=body)
    assert r.status_code == 201 and r.json()["predicted_class"] == 0 and r.json()["threshold"] == 0.5


def test_prediction_rejects_bad_input(client):
    client.post("/v1/events", json=make_event())
    assert client.post("/v1/events/manual-1/predictions", json={**_prediction(), "risk_score": 1.5}).status_code == 422
    assert client.post("/v1/events/manual-1/predictions", json=_prediction("other")).status_code == 422
    assert client.post("/v1/events/missing/predictions", json=_prediction("missing")).status_code == 404


def test_recommendation_review_flow(client):
    client.post("/v1/events", json=make_event())
    pred = client.post("/v1/events/manual-1/predictions", json=_prediction()).json()
    rec_body = {"prediction_id": pred["prediction_id"], "idempotency_key": "rec-manual-1",
                "evidence_status": "missing", "risk_summary": "High late-delivery risk.",
                "recommended_actions": [{"action": "Contact carrier", "rationale": "SOP-3",
                                         "evidence_ids": [], "requires_human_approval": True}],
                "missing_information": ["current carrier capacity"]}
    r1 = client.post("/v1/events/manual-1/recommendations", json=rec_body)
    assert r1.status_code == 201
    r2 = client.post("/v1/events/manual-1/recommendations", json=rec_body)
    assert r2.status_code == 200 and r2.json()["recommendation_id"] == r1.json()["recommendation_id"]
    assert client.get("/v1/events/manual-1").json()["event"]["status"] == "analyzed"

    listed = client.get("/v1/recommendations?status=pending_review").json()
    assert {key: listed[0]["order_context"][key] for key in ("data_class", "category", "customer_group", "shipping_method", "destination")} == {
        "data_class": "synthetic_test", "category": "Sporting Goods", "customer_group": "Consumer",
        "shipping_method": "Standard Class", "destination": "Southeast Asia",
    }
    assert listed[0]["order_context"]["received_at"]

    rid = r1.json()["recommendation_id"]
    rv = client.post(f"/v1/recommendations/{rid}/reviews", json={"reviewer": "ops-1", "decision": "approved"})
    assert rv.status_code == 201
    assert len(client.get(f"/v1/recommendations/{rid}/reviews").json()) == 1
    assert client.get("/v1/events/manual-1").json()["recommendations"][0]["status"] == "approved"


def test_status_patch_and_filter(client):
    client.post("/v1/events", json=make_event())
    client.post("/v1/events", json=make_event("manual-2", source_record_id="s2"))
    client.patch("/v1/events/manual-2/status", json={"status": "failed", "reason": "ML API timeout"})
    page = client.get("/v1/events", params={"status": "failed"}).json()
    assert page["total"] == 1 and page["items"][0]["status_reason"] == "ML API timeout"

def test_backlog_exceeds_ui_and_workflow_page_limits(client):
    from app.db import SessionLocal
    from app.models import Recommendation

    assert client.post("/v1/events", json=make_event()).status_code == 201
    with SessionLocal() as db:
        db.add_all(Recommendation(event_id="manual-1", risk_summary="test", evidence_status="test",
                                  payload={}, status="pending_review" if i < 501 else "approved")
                   for i in range(502))
        db.commit()
    result = client.get("/v1/approval-backlog")
    assert result.status_code == 200
    assert result.json()["pending_approvals"] == 501
    assert result.json()["oldest_created_at"]
