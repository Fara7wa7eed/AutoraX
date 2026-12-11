from uuid import uuid4

from conftest import make_event


def test_exposure_requires_two_open_shipments_in_same_dataset(client):
    admin = {"X-Admin-Token": "test-admin"}
    url = "/v1/recovery/exposure-groups"
    assert client.get(url).status_code == 401
    reviewer = client.post("/v1/recovery/reviewers", headers=admin,
                           json={"reviewer_id": "planner", "region": "*"}).json()
    paths = []
    for event_id, dataset in [("a", "day"), ("b", "day"), ("c", "night")]:
        event = make_event(event_id, data_class="operational_input", source_dataset=dataset)
        assert client.post("/v1/events", json=event).status_code == 201
        rec = client.post(f"/v1/events/{event_id}/recommendations", json={
            "risk_summary": "Review delay", "evidence_status": "partial", "recommended_actions": [
                {"action": "Check carrier", "rationale": "Review delay", "evidence_ids": [],
                 "requires_human_approval": True}]})
        rid = rec.json()["recommendation_id"]
        review = client.post(f"/v1/recommendations/{rid}/reviews",
                             headers={"X-Reviewer-Token": reviewer["token"]},
                             json={"decision": "approved", "reviewer": "planner"})
        assert review.status_code == 201
        iid = client.get(f"/v1/recovery/cases/{rid}").json()["handoff"]["intervention_id"]
        path = f"/v1/recovery/handoffs/{iid}"
        assert client.post(path + "/sandbox-failure", headers=admin, json={
            "attempt_id": str(uuid4()), "kind": "invalid_request"}).status_code == 200
        paths.append(path)
    assert client.get(url, headers=admin).json() == {"group_count": 1, "groups": [{
        "region": "Southeast Asia", "shipping_mode": "Standard Class", "source_dataset": "day",
        "data_class": "operational_input", "shipments": 2, "interventions": 2}]}
    assert client.post(paths[0] + "/retry", headers=admin).status_code == 200
    assert client.get(url, headers=admin).json() == {"group_count": 0, "groups": []}


def test_staged_retry_reserves_lane_until_receipt(client):
    admin = {"X-Admin-Token": "test-admin"}
    url = "/v1/recovery/exposure-groups"
    assert client.get(url).status_code == 401
    reviewer = client.post("/v1/recovery/reviewers", headers=admin,
                           json={"reviewer_id": "planner", "region": "*"}).json()
    paths = []
    for event_id, dataset in [("a", "day"), ("b", "day"), ("c", "night")]:
        event = make_event(event_id, data_class="operational_input", source_dataset=dataset)
        assert client.post("/v1/events", json=event).status_code == 201
        rec = client.post(f"/v1/events/{event_id}/recommendations", json={
            "risk_summary": "Review delay", "evidence_status": "partial", "recommended_actions": [
                {"action": "Check carrier", "rationale": "Review delay", "evidence_ids": [],
                 "requires_human_approval": True}]})
        rid = rec.json()["recommendation_id"]
        review = client.post(f"/v1/recommendations/{rid}/reviews",
                             headers={"X-Reviewer-Token": reviewer["token"]},
                             json={"decision": "approved", "reviewer": "planner"})
        assert review.status_code == 201
        iid = client.get(f"/v1/recovery/cases/{rid}").json()["handoff"]["intervention_id"]
        path = f"/v1/recovery/handoffs/{iid}"
        assert client.post(path + "/sandbox-failure", headers=admin, json={
            "attempt_id": str(uuid4()), "kind": "temporary"}).status_code == 200
        paths.append(path)

    from datetime import datetime, timedelta, timezone
    from sqlalchemy import update
    from app.db import SessionLocal
    from app.models import fulfillment_failures

    with SessionLocal() as db:
        db.execute(update(fulfillment_failures).values(next_retry=datetime.now(timezone.utc)-timedelta(minutes=1)))
        db.commit()
    sweep = "/v1/recovery/retry-due"
    assert client.post(sweep, headers=admin).json()["queued"] == 2
    assert client.post(sweep, headers=admin).json()["queued"] == 0
    pending = client.get("/v1/recovery/sandbox-pending", headers=admin).json()
    for row in pending:
        assert client.post("/v1/recovery/handoffs/" + row["intervention_id"] + "/sandbox-ack", headers=admin).status_code == 200
    assert client.post(sweep, headers=admin).json()["queued"] == 1
