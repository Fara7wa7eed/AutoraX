from datetime import datetime, timedelta, timezone
from sqlalchemy import update
from conftest import make_event
from app.db import SessionLocal
from app.models import recovery_cases

ADMIN = {"X-Admin-Token":"test-admin"}


def test_recovery_decision_ack_reconciliation_and_evidence(client):
    reviewer = {"reviewer_id":"cairo-ops","region":"*"}
    assert client.post("/v1/recovery/reviewers",json=reviewer).status_code == 401
    token = client.post("/v1/recovery/reviewers",json=reviewer,headers=ADMIN).json()["token"]
    event = make_event(data_class="operational_input")
    assert client.post("/v1/events",json=event).status_code == 201
    rec = client.post("/v1/events/manual-1/recommendations",json={"risk_summary":"Review shipment",
        "evidence_status":"missing","recommended_actions":[{"action":"Contact carrier","rationale":"Check",
        "evidence_ids":[],"requires_human_approval":True}],"missing_information":[]})
    assert rec.status_code == 201, rec.text
    rid = rec.json()["recommendation_id"]
    url = f"/v1/recovery/cases/{rid}"
    assert client.get(url).json()["reviewer_id"] == "cairo-ops"
    with SessionLocal() as db:
        db.execute(update(recovery_cases).values(deadline=datetime.now(timezone.utc)-timedelta(minutes=1)))
        db.commit()
    assert client.post("/v1/recovery/sweep",headers=ADMIN).json()["escalated"] == 1
    assert client.post("/v1/recovery/sweep",headers=ADMIN).json()["escalated"] == 0
    decision = {"decision":"approved","reviewer":"spoofed"}
    reviews = f"/v1/recommendations/{rid}/reviews"
    assert client.post(reviews,json=decision).status_code == 401
    auth = {"X-Reviewer-Token":token}
    result = client.post(reviews,json=decision,headers=auth)
    assert result.json()["reviewer"] == "cairo-ops", result.text
    assert client.post(reviews,json=decision,headers=auth).status_code == 409
    iid = client.get(url).json()["handoff"]["intervention_id"]
    action = f"/v1/recovery/handoffs/{iid}"
    outcome = {"result":"successful","evidence":"Disposable carrier receipt"}
    assert client.post(action+"/sandbox-outcome",json=outcome,headers=ADMIN).status_code == 409
    first = client.post(action+"/sandbox-ack",headers=ADMIN)
    assert first.status_code == 200
    assert client.post(action+"/sandbox-ack",headers=ADMIN).json() == first.json()
    assert client.post(action+"/sandbox-outcome",json=outcome,headers=ADMIN).json()["evidence_class"] == "simulated"
    final = client.get(url).json()
    assert final["state"] == "closed"
    assert sum(e["action"] == "sandbox_acknowledged" for e in final["timeline"]) == 1

def test_failed_sandbox_intervention_requires_new_decision(client):
    token = client.post("/v1/recovery/reviewers",json={"reviewer_id":"planner","region":"*"},headers=ADMIN).json()["token"]
    assert client.post("/v1/events",json=make_event(data_class="operational_input")).status_code == 201
    payload = {"risk_summary":"Delivery risk","evidence_status":"partial","recommended_actions":[
        {"action":a,"rationale":"Check availability","evidence_ids":[],"requires_human_approval":True}
        for a in ["PRIORITISE","RESOURCE_SPLIT"]]}
    r = client.post("/v1/events/manual-1/recommendations",json=payload)
    assert r.status_code == 201,r.text
    rid = r.json()["recommendation_id"]
    for attempt in range(2):
        assert client.post(f"/v1/recommendations/{rid}/reviews",json={"decision":"approved","reviewer":"planner"},
                           headers={"X-Reviewer-Token":token}).status_code == 201
        iid = client.get(f"/v1/recovery/cases/{rid}").json()["handoff"]["intervention_id"]
        base = f"/v1/recovery/handoffs/{iid}"
        assert client.post(base+"/sandbox-ack",headers=ADMIN).status_code == 200
        result = client.post(base+"/sandbox-outcome",json={"result":"unsuccessful","evidence":"sandbox failure receipt"},headers=ADMIN)
        assert result.status_code == 200,result.text
        rid = result.json()["next_recommendation_id"]
        if attempt == 0:
            case = client.get(f"/v1/recovery/cases/{rid}").json()
            assert case["state"] == "pending" and case["handoff"] is None
        else:
            assert rid is None

def test_assignment_permissions_reminder_and_unavailability(client):
    for name,role in [("a","logistics_planner"),("b","logistics_planner"),("m","manager")]:
        resp=client.post("/v1/recovery/reviewers",json={"reviewer_id":name,"region":"*","role":role},headers=ADMIN)
        assert resp.status_code==201
    assert client.post("/v1/events",json=make_event(data_class="operational_input")).status_code==201
    result=client.post("/v1/events/manual-1/recommendations",json={"risk_summary":"Review","evidence_status":"partial",
        "recommended_actions":[{"action":"Check carrier","rationale":"Policy","evidence_ids":[],"requires_human_approval":True}]})
    rid=result.json()["recommendation_id"]
    url=f"/v1/recovery/cases/{rid}"
    assert client.get(url).json()["reviewer_id"]=="a"
    assert client.post(url+"/assign",headers=ADMIN,json={"reviewer_id":"m"}).status_code==422
    changed=client.put("/v1/recovery/reviewers/a/profile",headers=ADMIN,json={"role":"logistics_planner","available":False})
    assert changed.json()["reassigned"]==1
    assert client.get(url).json()["reviewer_id"]=="b"
    with SessionLocal() as db:
        db.execute(update(recovery_cases).values(deadline=datetime.now(timezone.utc)+timedelta(minutes=5)))
        db.commit()
    assert client.post("/v1/recovery/sweep",headers=ADMIN).json()["in_app_reminders"]==1
    assert client.post("/v1/recovery/sweep",headers=ADMIN).json()["in_app_reminders"]==0

def test_failure_replay_cannot_duplicate_or_redispatch_ambiguous_handoff(client):
    from uuid import uuid4
    from app.models import fulfillment_failures
    token=client.post("/v1/recovery/reviewers",headers=ADMIN,json={"reviewer_id":"planner","region":"*"}).json()["token"]
    client.post("/v1/events",json=make_event(data_class="operational_input"))
    rec=client.post("/v1/events/manual-1/recommendations",json={"risk_summary":"Risk","evidence_status":"partial",
        "recommended_actions":[{"action":"Check","rationale":"Policy","evidence_ids":[],"requires_human_approval":True}]})
    rid=rec.json()["recommendation_id"]
    client.post(f"/v1/recommendations/{rid}/reviews",headers={"X-Reviewer-Token":token},
                json={"decision":"approved","reviewer":"authenticated"})
    iid=client.get(f"/v1/recovery/cases/{rid}").json()["handoff"]["intervention_id"]
    path=f"/v1/recovery/handoffs/{iid}"
    first={"attempt_id":str(uuid4()),"kind":"temporary"}
    assert client.post(path+"/sandbox-failure",headers=ADMIN,json=first).json()["state"]=="retry_wait"
    assert client.post("/v1/recovery/retry-due",headers=ADMIN).json()["queued"]==0
    with SessionLocal() as db:
        db.execute(update(fulfillment_failures).values(next_retry=datetime.now(timezone.utc)-timedelta(minutes=1)));db.commit()
    assert client.post("/v1/recovery/retry-due",headers=ADMIN).json()["queued"]==1
    assert client.post(path+"/sandbox-failure",headers=ADMIN,json={"attempt_id":str(uuid4()),"kind":"invalid_request"}).json()["state"]=="dead_letter"
    assert client.get("/v1/recovery/incidents",headers=ADMIN).json()[0]["state"]=="dead_letter"
    assert client.post(path+"/retry",headers=ADMIN).status_code==200
    assert client.post(path+"/sandbox-failure",headers=ADMIN,json=first).json()=={"duplicate":True,"attempts":1}
    assert client.post(path+"/sandbox-failure",headers=ADMIN,json={"attempt_id":str(uuid4()),"kind":"acknowledgement_unknown"}).json()["state"]=="reconcile"
    assert client.post(path+"/retry",headers=ADMIN).status_code==409
    assert client.post(path+"/sandbox-ack",headers=ADMIN).json()["receipt"]=="sandbox-"+iid
    assert client.get("/v1/recovery/incidents",headers=ADMIN).json()==[]
    metrics=client.get("/v1/recovery/report").json()["metrics"]
    assert metrics["decisions"]==metrics["sandbox_receipts"]==1
    assert metrics["simulated_success_rate_pct"] is None
    assert "sla_compliance_pct" in client.get("/v1/recovery/report?format=csv").text
