"""Short-lived, read-only tool scopes for n8n agents."""
import base64
import hashlib
import hmac
import json
import time

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .errors import ApiError
from .models import Event, Prediction, Recommendation, notices, tracking, source_movements
from .routers.ops import require_admin
from .tracking import Question, history, visible

router = APIRouter(tags=["n8n agent tools"])


def signature(payload):
    return hmac.new(settings.n8n_agent_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def issue(subject, purpose):
    payload = base64.urlsafe_b64encode(json.dumps([subject, purpose, int(time.time()) + 90]).encode()).decode()
    return f"{payload}.{signature(payload)}"


def scope(token, purpose):
    denied = ApiError(401, "agent_scope", "Invalid or expired agent scope.")
    if len(settings.n8n_agent_secret) < 32 or len(token) > 1024:
        raise denied
    payload, separator, mac = token.partition(".")
    if not separator or not hmac.compare_digest(signature(payload), mac):
        raise denied
    subject, kind, expires = json.loads(base64.urlsafe_b64decode(payload))
    if expires <= time.time() or kind != purpose:
        raise denied
    return subject


@router.get("/v1/agent-tools/customer")
def customer_evidence(x_agent_scope: str = Header(""), db: Session = Depends(get_db)):
    token_hash = scope(x_agent_scope, "customer")
    row = db.execute(select(tracking).where(tracking.c.token == token_hash)).mappings().first()
    if row is None:
        raise ApiError(404, "order_unavailable", "The tracking code is no longer active.")
    data = visible(row)
    data.pop("strategy", None)
    data.pop("version", None)
    data["messages"] = [{k:v for k,v in item.items() if k != "strategy"}
                        for item in history(db, row["event_id"])[:12]]
    return data


def require_operational_order(db, event_id):
    event = db.get(Event, event_id)
    if event is None or event.data_class != "operational_input":
        raise ApiError(404, "order_unavailable", "Operational order unavailable.")
    return event


@router.get("/v1/agent-tools/operator")
def operator_evidence(x_agent_scope: str = Header(""), db: Session = Depends(get_db)):
    event_id = scope(x_agent_scope, "operator")
    return order_evidence(db, require_operational_order(db, event_id))


def order_evidence(db, event):
    event_id = event.event_id
    row = db.execute(select(tracking).where(tracking.c.event_id == event_id)).mappings().first()
    scans = db.execute(select(notices.c.at, notices.c.stage, notices.c.location, notices.c.message)
                       .where(notices.c.event_id == event_id).order_by(notices.c.at.desc()).limit(20))
    independent = db.scalars(select(source_movements.c.payload).where(source_movements.c.event_id==event_id)
                             .order_by(source_movements.c.occurred_at.desc()).limit(12)).all()
    return {"source_records":[json.loads(payload) for payload in independent],
            "reference":event.source_record_id, "current":visible(row) if row else None,
            "records":[dict(item) for item in scans.mappings()],
            "limitations":["Checkpoint entries do not establish root cause.",
                           "Resource availability and carrier capacity require separate confirmation."]}


@router.post("/v1/dispatch/orders/{event_id}/investigate", dependencies=[Depends(require_admin)])
def investigate(event_id: str, body: Question, db: Session = Depends(get_db)):
    event = db.get(Event, event_id)
    if settings.autorax_mode == "competition_demo" and event is not None and event.data_class == "synthetic_test":
        from .tracking import history
        updates = history(db, event_id)
        latest = updates[0] if updates else None
        checkpoint = f"{latest['stage']} at {latest['location']}." if latest else "No checkpoint has been recorded."
        return {"answer": f"Demo order {event.source_record_id}. {checkpoint} Review its delivery commitment and compare recovery options in Digital Twin."}
    if event is None or event.data_class != "operational_input":
        raise ApiError(404, "order_unavailable", "Operational order unavailable.")
    if settings.python_rag_enabled:
        from .rag.approved import answer as python_answer
        from .recovery_incidents import incident_records
        from .twin_crosswalk import resolve_mapping

        evidence = order_evidence(db,event)
        evidence["dispatch_incidents"] = [dict(row) for row in incident_records(db, event_id)]
        prediction = db.scalar(select(Prediction).where(Prediction.event_id==event_id)
                               .order_by(Prediction.created_at.desc()).limit(1))
        if prediction:
            evidence["prediction"] = {"risk_score":prediction.risk_score,"model_version":prediction.model_version}
        recommendation = db.scalar(select(Recommendation).where(Recommendation.event_id==event_id)
                                   .order_by(Recommendation.created_at.desc()).limit(1))
        if recommendation:
            evidence["recommendation"] = {"status":recommendation.status,"risk_summary":recommendation.risk_summary}
        question = body.question.casefold()
        if any(term in question for term in ("simulation","digital twin","محاكاة")):
            evidence["digital_twin"] = twin_evidence(db,event_id,None,resolve_mapping(db,event_id))
        return python_answer(db,body.question,"operator",evidence)
    evidence = order_evidence(db, event)
    current = evidence["current"]
    answer = (f"Latest recorded checkpoint: {current['stage']} at {current['location']}."
              if current else "No checkpoint has been recorded.")
    return {"answer": answer, "citations": []}


def approved_knowledge(query, audience, db):
    from .rag.approved import retrieve

    return {"source": "Python approved knowledge",
            "hits": retrieve(db, query, audience, semantic=settings.python_rag_enabled)}


@router.get("/v1/agent-tools/customer/policy")
def customer_policy(q: str = Query(min_length=2,max_length=240), x_agent_scope: str = Header(""),
                    db: Session = Depends(get_db)):
    customer_evidence(x_agent_scope,db)
    return approved_knowledge(q, "customer", db)


@router.get("/v1/agent-tools/operator/policy")
def operator_policy(q: str = Query(min_length=2, max_length=240), x_agent_scope: str = Header(""),
                    db: Session = Depends(get_db)):
    require_operational_order(db, scope(x_agent_scope, "operator"))
    return approved_knowledge(q, "operator", db)


@router.get("/v1/agent-tools/operator/twin")
def operator_twin(scenario_id: str | None = Query(None, max_length=64), x_agent_scope: str = Header(""),
                  db: Session = Depends(get_db)):
    from .twin_crosswalk import resolve_mapping

    event_id = scope(x_agent_scope, "operator")
    require_operational_order(db, event_id)
    mapping = resolve_mapping(db,event_id)
    return twin_evidence(db,event_id,scenario_id,mapping)


def twin_evidence(db,event_id,scenario_id,mapping):
    from .twin import data, engine

    if not scenario_id and mapping:
        scenario_id = mapping["scenario_id"]
    if not scenario_id:
        return {"mode":"simulation", "scenarios":[{"id":row["scenario_id"], "family":row["scenario_family"]}
                for row in data.tables()["scenarios"][:25]]}
    run = engine.run(scenario_id, n_replications=4)
    return {"mode":"simulation", "scenario":scenario_id, "replications":4,
            "relationship":mapping if mapping and mapping["scenario_id"]==scenario_id else None,
            "assumption":"Benchmark estimates remain simulated. Reported inventory and capacity are context; the simulator uses the scenario assumptions." if mapping and mapping["scenario_id"]==scenario_id else
                         "The selected benchmark scenario has no verified mapping to this order.",
            "alternatives":[{**row, "recovery_days":run["metrics"][row["strategy_id"]].get("max_recovery_days_mean")}
                            for row in engine.rank(run["metrics"])]}
