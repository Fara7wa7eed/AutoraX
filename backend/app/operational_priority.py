"""Operational priority rules and transactional recovery-case creation."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .models import Event, Recommendation, tracking
from .recovery import open_case

RULE_VERSION = "overdue-v1"


def classify(row, at=None):
    if not row or row["stage"] == "Delivered":
        return "LOW", "Delivered or awaiting a recorded commitment."
    at = at or datetime.now(timezone.utc)
    promise = datetime.fromisoformat(row["promised_at"] or row["due"])
    hours = (at - promise).total_seconds() / 3600
    if hours >= 4:
        return "HIGH", f"Recorded commitment passed {hours:.1f} hours ago."
    if hours >= -2:
        return "MEDIUM", "Commitment is due within two hours or overdue by less than four hours."
    return "LOW", "More than two hours remain before the recorded commitment."


def provenance(row):
    source = row["promise_source"] or "stored_estimate"
    return {"source": source, "confidence": "operator_recorded" if source == "operator" else "inferred",
            "independently_verified": False}


def pending_high(db, at):
    candidates = db.execute(select(Event, tracking).join(tracking, tracking.c.event_id == Event.event_id)
                            .where(Event.data_class == "operational_input", tracking.c.stage != "Delivered")).all()
    for result in candidates:
        event = result[0]
        row = result._mapping
        priority, reason = classify(row, at)
        if priority != "HIGH":
            continue
        key = "operational-overdue:" + event.event_id
        existing = db.scalar(select(Recommendation).where(Recommendation.idempotency_key == key))
        if existing:
            if existing.status == "pending_review":
                yield event, existing
            continue
        action = {
            "Factory": "PRIORITISE", "Storage in": "PRIORITISE", "Storage out": "PRIORITISE",
            "Shipping": "CUSTOMER_NOTICE", "Market": "CUSTOMER_NOTICE",
        }[row["stage"]]
        summary = f"{reason} Last recorded at {row['location']} ({row['stage']}). Verify the cause with that team."
        recommendation = Recommendation(event_id=event.event_id, idempotency_key=key, risk_summary=summary,
            evidence_status="partial", payload={
                "risk_summary":summary, "evidence_status":"partial", "priority_rule":RULE_VERSION,
                "promise_provenance":provenance(row),
                "recommended_actions":[{"action":action, "rationale":"Confirm capacity and the latest checkpoint before acting.",
                                       "requires_human_approval":True, "evidence_ids":[]},
                                       {"action":"NO_ACTION", "rationale":"Keep the current route while requesting a verified update.",
                                        "requires_human_approval":True, "evidence_ids":[]}]})
        try:
            with db.begin_nested():
                db.add(recommendation)
                db.flush()
                open_case(db,recommendation,event)
        except IntegrityError:
            existing = db.scalar(select(Recommendation).where(Recommendation.idempotency_key == key))
            if existing is None:
                raise
            recommendation = existing
        if recommendation.status == "pending_review":
            yield event, recommendation
