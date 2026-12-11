"""Read-only authoritative operational lookups and n8n synchronization."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..errors import ApiError
from ..models import ActionReview, Event, OperationalReview, Outcome, Prediction, Recommendation, WorkflowExecution, new_id, utcnow
from ..predictor import get_predictor
from .ops import require_admin

def require_operational_admin(_: None = Depends(require_admin)):
    if not settings.admin_token or settings.admin_token == "change-me":
        raise ApiError(503, "operational_auth_unconfigured", "Configure a dedicated administrator token for operational access.")


router = APIRouter(prefix="/v1/operational-reviews", tags=["operational reviews"],
                   dependencies=[Depends(require_operational_admin)])
FINAL = ("approved", "rejected")
CAIRO = ZoneInfo("Africa/Cairo")
WORKFLOW = "WF-20 Review Decisions & Operational RAG Sync"


def as_utc(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def authoritative():
    return (
        select(ActionReview.review_id, Recommendation.event_id,
               func.row_number().over(partition_by=Recommendation.event_id, order_by=(
                   ActionReview.created_at.desc(), ActionReview.review_id.desc())).label("position"))
        .join(Recommendation, Recommendation.recommendation_id == ActionReview.recommendation_id)
        .subquery()
    )


def rows_query():
    latest = authoritative()
    return (
        select(Event, Recommendation, ActionReview, Prediction, Outcome).select_from(Event)
        .join(latest, (latest.c.event_id == Event.event_id) & (latest.c.position == 1))
        .join(ActionReview, ActionReview.review_id == latest.c.review_id)
        .join(Recommendation, Recommendation.recommendation_id == ActionReview.recommendation_id)
        .outerjoin(Prediction, Prediction.prediction_id == Recommendation.prediction_id)
        .outerjoin(Outcome, Outcome.event_id == Event.event_id)
        .where(ActionReview.decision.in_(FINAL), Recommendation.status == ActionReview.decision,
               func.length(func.trim(ActionReview.reviewer)) > 0)
    )


def to_record(row):
    event, recommendation, review, prediction, outcome = row
    fields = event.features
    metadata = event.order_metadata or {}
    quantity, price = fields.get("item_quantity"), fields.get("product_price")
    discount = fields.get("item_discount_rate")
    order_value = metadata.get("order_value")
    if order_value is None and all(isinstance(x, (int, float)) for x in (quantity, price, discount)):
        order_value = round(quantity * price * (1 - discount), 2)
    payload = recommendation.payload
    return {
        "event_id": event.event_id, "order_id": event.source_record_id, "data_class": event.data_class,
        "order_name": metadata.get("order_name") or fields.get("order_name"), "order_description": metadata.get("order_description"),
        "order_date": as_utc(event.event_time),
        "supplier": {"id": metadata.get("supplier_id"), "name": metadata.get("supplier_name")},
        "product": {"product_name": metadata.get("product_name") or fields.get("product_name"),
                    "category_name": fields.get("category_name"), "product_card_id": fields.get("product_card_id")},
        "quantity": quantity, "order_value": order_value,
        "ai_assessment": {
            "risk_score": prediction.risk_score if prediction else None,
            "risk_tier": (payload.get("risk_tier") or payload.get("tier") or
                          (get_predictor().tier(prediction.risk_score, fields.get("shipping_mode", "")) if prediction else None)),
            "risk_summary": recommendation.risk_summary,
            "risk_reasons": payload.get("likely_contributing_factors", []),
            "recommendations": payload.get("recommended_actions", []),
        },
        "human_review": {"id": review.review_id, "decision": review.decision, "reviewer": review.reviewer,
                         "reason": review.reason, "reviewed_at": as_utc(review.created_at)},
        "processing_status": event.status,
        "latest_outcome": ({"status": outcome.outcome, "source": outcome.source,
                            "recorded_at": as_utc(outcome.closed_at)} if outcome else None),
        "last_updated_at": max(filter(None, (as_utc(event.updated_at), as_utc(review.created_at),
                                           as_utc(outcome.created_at) if outcome else None))),
    }


class SyncRequest(BaseModel):
    event_id: str | None = Field(None, max_length=80)


@router.post("/sync")
def sync(body: SyncRequest, db: Session = Depends(get_db)):
    finalized = rows_query()
    snapshots = OperationalReview.__table__
    if body.event_id:
        finalized = finalized.where(Event.event_id == body.event_id)
    active = finalized.with_only_columns(Event.event_id)
    obsolete = delete(snapshots).where(~snapshots.c.event_id.in_(active))
    if body.event_id:
        obsolete = obsolete.where(snapshots.c.event_id == body.event_id)
    removed = db.execute(obsolete).rowcount
    query = finalized.outerjoin(OperationalReview, OperationalReview.event_id == Event.event_id)
    query = query.where(or_(OperationalReview.event_id.is_(None),
                            OperationalReview.review_id != ActionReview.review_id,
                            Event.updated_at > OperationalReview.synced_at,
                            Outcome.created_at > OperationalReview.synced_at))
    when = utcnow()
    rows = db.execute(query.order_by(Event.event_id).limit(200)).all()
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    for row in rows:
        record = to_record(row)
        values = {"review_id": record["human_review"]["id"], "record": jsonable_encoder(record), "synced_at": when}
        statement = insert(snapshots).values(event_id=record["event_id"], **values)
        db.execute(statement.on_conflict_do_update(index_elements=["event_id"], set_=values,
                   where=snapshots.c.synced_at <= statement.excluded.synced_at))
    db.add(WorkflowExecution(execution_id=f'review-sync:{new_id()}', workflow=WORKFLOW, stage="operational_reviews_synced", status="succeeded",
                             event_id=rows[0][0].event_id if body.event_id and rows else None,
                             finished_at=when))
    db.commit()
    return {"updated": len(rows), "removed": removed, "more_possible": len(rows) == 200}


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str | None = Field(None, min_length=1, max_length=120)
    supplier: str | None = Field(None, min_length=1, max_length=120)
    decision: Literal["approved", "rejected"] | None = None
    risk_tier: Literal["HIGH", "MEDIUM", "LOW"] | None = None
    max_risk_score: float | None = Field(None, ge=0, le=1)
    period: Literal["today", "this_week"] | None = None
    verified_outcome_only: bool = False
    offset: int = Field(0, ge=0)
    limit: int = Field(30, ge=1, le=100)


@router.post("/lookup")
def lookup(body: Lookup, db: Session = Depends(get_db)):
    query = rows_query()
    if body.order_id:
        match = or_(Event.event_id == body.order_id, Event.source_record_id == body.order_id)
        matches = db.execute(select(Event.event_id, Event.source_dataset).where(match).limit(21)).all()
        exact = next((event_id for event_id, _ in matches if event_id == body.order_id), None)
        if not matches:
            return {"status": "order_not_found"}
        if not exact and len(matches) > 1:
            return {"status": "ambiguous_order", "matches": [{"event_id": key, "source": source} for key, source in matches[:20]]}
        row = db.execute(query.where(Event.event_id == (exact or matches[0][0]))).first()
        if not row:
            return {"status": "pending", "message": "This order does not have a finalized human review decision yet."}
        return {"status": "finalized", "records": [to_record(row)]}

    if body.period:
        today = utcnow().astimezone(CAIRO).date()
        start = today if body.period == "today" else today - timedelta(days=today.weekday())
        end = start + timedelta(days=1 if body.period == "today" else 7)
        query = query.where(ActionReview.created_at >= datetime.combine(start, datetime.min.time(), CAIRO).astimezone(timezone.utc),
                            ActionReview.created_at < datetime.combine(end, datetime.min.time(), CAIRO).astimezone(timezone.utc))
    supplier_id = Event.order_metadata["supplier_id"].as_string()
    supplier_name = Event.order_metadata["supplier_name"].as_string()
    if body.supplier:
        name = body.supplier.strip().casefold()
        query = query.where(or_(func.lower(supplier_id) == name, func.lower(supplier_name) == name))
    if body.verified_outcome_only:
        query = query.where(Outcome.source == "real")
    if body.max_risk_score is not None:
        query = query.where(Prediction.risk_score <= body.max_risk_score)
    stats = defaultdict(Counter)
    reasons = defaultdict(Counter)
    counts = Counter()
    matching = 0
    records = []
    with db.execute(query.order_by(ActionReview.created_at.desc(), ActionReview.review_id.desc()).execution_options(yield_per=200)) as rows:
        for row in rows:
            record = to_record(row)
            if body.risk_tier and record["ai_assessment"]["risk_tier"] != body.risk_tier:
                continue
            review = record["human_review"]
            decision = review["decision"]
            supplier = record["supplier"]
            if supplier["id"] or supplier["name"]:
                key = (supplier["id"], supplier["name"])
                stats[key][decision] += 1
                if decision == "rejected" and review["reason"]:
                    reasons[key][review["reason"]] += 1
            counts[decision] += 1
            if body.decision and body.decision != decision:
                continue
            if body.offset <= matching < body.offset + body.limit:
                records.append(record)
            matching += 1
    if body.supplier and len({key[0] or key[1] for key in stats}) > 1 and not any(key[0] and str(key[0]).casefold() == name for key in stats):
        return {"status": "ambiguous_supplier", "matches": [{"id": k[0], "name": k[1]} for k in stats][:20]}
    suppliers = [{"supplier": {"id": k[0], "name": k[1]}, "reviewed": sum(c.values()), "approved": c["approved"],
                  "rejected": c["rejected"], "rejection_rate": c["rejected"] / sum(c.values()),
                  "top_exact_rejection_reasons": reasons[k].most_common(5)} for k, c in stats.items()]
    suppliers.sort(key=lambda item: (item["rejection_rate"], item["reviewed"]), reverse=True)
    return {"status": "finalized", "reviewed": sum(counts.values()), "approved": counts["approved"],
            "rejected": counts["rejected"], "matching_orders": matching, "records": records,
            "next_offset": body.offset + len(records) if body.offset + len(records) < matching else None,
            "supplier_count": len(suppliers), "suppliers": suppliers[:100],
            "processing_note": "Processing status is the recorded AutoraX workflow state. Approval alone does not verify fulfillment. Replay outcomes are test labels."}
