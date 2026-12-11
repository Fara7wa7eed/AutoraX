"""End-to-end smoke test against a running backend (stdlib only).

python deploy/smoke_test.py [base_url]   (default http://localhost:8000)
Uses its own replay cursor, so it does not move the n8n cursor.
"""
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")


def call(method, path, body=None, expect=(200, 201)):
    req = urllib.request.Request(BASE + path, method=method, headers={"Content-Type": "application/json", **({"X-Admin-Token": os.environ["ADMIN_TOKEN"]} if path.startswith(("/v1/pipeline/", "/v1/sim/")) else {})},
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            status, data = r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        status, data = e.code, json.loads(e.read() or b"null")
    if status not in expect:
        sys.exit(f"FAIL {method} {path}: {status} {data}")
    print(f"ok   {method} {path} -> {status}")
    return data


cursor = f"smoke-{uuid.uuid4().hex[:8]}"
call("GET", "/health")
print("     db:", call("GET", "/ready")["database"])
batch = call("GET", f"/v1/sim/next-batch?cursor={cursor}&size=3")
print("     replay data_class:", batch["events"][0]["data_class"], "first id:", batch["events"][0]["event_id"])
call("POST", f"/v1/sim/commit?cursor={cursor}", {"batch_token": batch["batch_token"]})
# Fresh synthetic event so reruns against the same database still exercise the full flow.
eid = f"smoke-{uuid.uuid4().hex[:12]}"
event = {"event_id": eid, "source_dataset": "smoke_test", "source_record_id": eid, "data_class": "synthetic_test",
         "features": batch["events"][0]["features"]}
call("POST", "/v1/events", event)
call("POST", "/v1/events", event, expect=(200,))  # duplicate ingest is a no-op
pred = call("POST", f"/v1/events/{eid}/predictions",
            {"event_id": eid, "prediction": 1, "risk_score": 0.9, "threshold": 0.5, "model_version": "smoke-mock",
             "feature_schema_version": "1.0.0-provisional", "warnings": ["mock prediction from smoke test"]})
call("POST", f"/v1/events/{eid}/recommendations",
     {"prediction_id": pred["prediction_id"], "idempotency_key": f"smoke-{eid}", "evidence_status": "missing",
      "risk_summary": "Smoke test recommendation (mock).", "missing_information": ["all evidence"]})
first = call("POST", "/v1/alerts", {"event_id": eid, "channel": "dashboard", "idempotency_key": f"smoke-{eid}"})
second = call("POST", "/v1/alerts", {"event_id": eid, "channel": "dashboard", "idempotency_key": f"smoke-{eid}"})
assert second["duplicate"] and second["alert_id"] == first["alert_id"], "duplicate alert not detected"
detail = call("GET", f"/v1/events/{eid}")
assert detail["event"]["status"] == "analyzed", detail["event"]["status"]
call("GET", "/v1/events/does-not-exist", expect=(404,))

# Orchestrated pipeline on its own cursor: predict -> recommend (HIGH) -> alert -> commit.
run = call("POST", f"/v1/pipeline/run-batch?cursor={cursor}-pipe&size=20")
print("     pipeline:", run["tiers"], "recommendations", run["recommendations"], "alerts_queued", run["alerts_queued"])
assert run["position"] == 20, run
queue = call("GET", "/v1/risk-queue?tier=HIGH&limit=5")
assert "target_late_delivery" not in json.dumps(queue)
if run["alerted_event_ids"]:
    hid = run["alerted_event_ids"][0]
    rec = next(r for r in call("GET", "/v1/recommendations?status=pending_review&limit=500") if r["event_id"] == hid)
    call("POST", f"/v1/recommendations/{rec['recommendation_id']}/reviews",
         {"reviewer": "smoke test", "decision": "approved", "reason": "smoke"})
    out = call("POST", "/v1/outcomes", {"event_id": hid, "source": "replay"}, expect=(200, 201))
    print("     LD-7 outcome:", out["outcome"], "-", out["note"])
answer = call("POST", "/v1/chat", {"message": "Who approves a shipping mode upgrade?"})
print("     chat evidence:", answer["evidence_status"], answer.get("citations"))
call("GET", "/v1/monitoring/summary")
print("     test ROC-AUC:", call("GET", "/v1/models/evaluation")["test"]["overall@0.5"]["roc_auc"])

# Digital twin (simulation).
print("     twin graph:", call("GET", "/v1/twin/graph")["node_types"])
sim = call("POST", "/v1/scenarios/run", {"scenario_id": "CASE-001", "n_replications": 5}, expect=(200, 201))
assert sim["data_mode"] == "simulation"
print("     CASE-001 best strategy:", sim["best_strategy"])

try:
    with urllib.request.urlopen(BASE + "/queue", timeout=10) as response:
        html = response.read().decode()
except urllib.error.URLError as exc:
    sys.exit(f"FAIL GET /queue: {exc}")
if '<div id="root">' not in html:
    sys.exit("FAIL GET /queue: dashboard missing. Build the frontend and restart the API.")
print("     dashboard deep link: ok")
print("SMOKE TEST PASSED for", eid)
