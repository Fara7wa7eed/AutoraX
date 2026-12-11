"""LD-7 follow-up: close a HIGH order with an outcome, and the monitoring summary (brief section 6).

source='replay' outcomes are derived from the historical benchmark label and are never a real result; the
label itself is still never returned, only the closure it implies.
"""
from datetime import datetime, timezone
from typing import Literal

from fastapi import BackgroundTasks, APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..review_sync import notify_review_sync
from ..db import get_db
from ..config import settings
from ..errors import ApiError
from ..models import OUTCOMES, Alert, Event, Outcome, Prediction, Recommendation
from ..predictor import get_predictor
from ..schemas import ID

router = APIRouter(prefix="/v1", tags=["outcomes & monitoring"])
REPLAY_CLASS = settings.replay_data_class

REPLAY_NOTE = "Derived from the configured replay dataset label; not a real delivery result."
OutcomeName = Literal["delivered_on_time", "delivered_late", "cancelled", "unresolved"]


class OutcomeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = ID
    source: Literal["replay", "real"]
    outcome: OutcomeName | None = None  # required for source='real'; derived for 'replay'
    closed_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)


class OutcomeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    outcome_id: str
    event_id: str
    outcome: str
    source: str
    closed_at: datetime
    notes: str | None
    created_at: datetime
    note: str | None = None


def _out(row: Outcome) -> OutcomeOut:
    return OutcomeOut.model_validate(row).model_copy(update={"note": REPLAY_NOTE if row.source == "replay" else None})


def event_tier(db: Session, ev: Event) -> str | None:
    """Tier of the event's prediction from the loaded model (thresholds are per shipping mode)."""
    p = get_predictor()
    score = db.scalar(select(Prediction.risk_score).where(Prediction.event_id == ev.event_id,
                                                          Prediction.model_version == p.meta["model_version"]))
    return None if score is None else p.tier(score, ev.features.get("shipping_mode", ""))


@router.post("/outcomes", response_model=OutcomeOut, status_code=201)
def close_outcome(body: OutcomeIn, response: Response, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    ev = db.get(Event, body.event_id)
    if ev is None:
        raise ApiError(404, "event_not_found", "event not found", {"event_id": body.event_id})
    tier = event_tier(db, ev)
    if tier != "HIGH":
        raise ApiError(409, "not_high_tier", "LD-7 follow-up outcomes are recorded for HIGH-tier orders only",
                       {"tier": tier})
    if body.source == "replay":
        if ev.target_late_delivery is None:
            raise ApiError(422, "no_replay_label", "event has no historical label to derive a replay outcome from")
        derived = "delivered_late" if ev.target_late_delivery == 1 else "delivered_on_time"
        if body.outcome not in (None, derived):
            raise ApiError(422, "replay_outcome_mismatch", "a replay outcome is derived from the label; omit outcome")
        outcome = derived
    elif body.outcome is None:
        raise ApiError(422, "outcome_required", "source 'real' needs an outcome", {"allowed": list(OUTCOMES)})
    else:
        outcome = body.outcome

    existing = db.scalar(select(Outcome).where(Outcome.event_id == ev.event_id))
    if existing is None:
        existing = Outcome(event_id=ev.event_id, outcome=outcome, source=body.source, notes=body.notes,
                           closed_at=body.closed_at or datetime.now(timezone.utc))
        db.add(existing)
        try:
            db.commit()
            background_tasks.add_task(notify_review_sync, ev.event_id)
            return _out(existing)
        except IntegrityError:  # concurrent close of the same order (unique event_id, migration 004)
            db.rollback()
            existing = db.scalar(select(Outcome).where(Outcome.event_id == ev.event_id))
    if (existing.outcome, existing.source) != (outcome, body.source):
        raise ApiError(409, "outcome_exists", "this order is already closed with a different outcome",
                       {"outcome": existing.outcome, "source": existing.source})
    response.status_code = 200
    return _out(existing)


@router.get("/events/{event_id}/outcome", response_model=OutcomeOut)
def get_outcome(event_id: str, db: Session = Depends(get_db)):
    row = db.scalar(select(Outcome).where(Outcome.event_id == event_id))
    if row is None:
        raise ApiError(404, "outcome_not_found", "no outcome recorded for this event", {"event_id": event_id})
    return _out(row)


@router.get("/monitoring/summary")
def monitoring_summary(db: Session = Depends(get_db)) -> dict:
    """Aggregates only (no per-event labels): late rate by tier and mode, alerts per day, review and outcome counts."""
    p = get_predictor()
    rows = db.execute(select(Event.features, Event.target_late_delivery, Prediction.risk_score)
                      .join(Prediction, Prediction.event_id == Event.event_id)
                      .where(Prediction.model_version == p.meta["model_version"],
                             Event.data_class == REPLAY_CLASS)).all()
    by_tier: dict[str, dict] = {}
    by_mode: dict[str, dict] = {}
    tier_by_mode: dict[str, dict[str, int]] = {}
    for features, target, score in rows:
        mode = features.get("shipping_mode", "unknown")
        tier = p.tier(score, mode)
        mix = tier_by_mode.setdefault(mode, {"HIGH": 0, "MEDIUM": 0, "LOW": 0})
        mix[tier] += 1
        for bucket, key in ((by_tier, tier), (by_mode, mode)):
            b = bucket.setdefault(key, {"predicted": 0, "labelled": 0, "late": 0})
            b["predicted"] += 1
            if target is not None:
                b["labelled"] += 1
                b["late"] += target
    for bucket in (by_tier, by_mode):
        for b in bucket.values():
            b["late_rate"] = round(b.pop("late") / b["labelled"], 4) if b["labelled"] else None
    day = func.date(Alert.sent_at)
    return {
        "data_mode": "historical_replay" if REPLAY_CLASS == "real_historical_benchmark" else "synthetic_test",
        "model_version": p.meta["model_version"],
        "events_by_status": dict(db.execute(select(Event.status, func.count()).where(
            Event.data_class == REPLAY_CLASS).group_by(Event.status)).all()),
        "late_rate_by_tier": by_tier,
        "late_rate_by_mode": by_mode,
        "tier_by_mode": tier_by_mode,
        "recommendations_by_status": dict(db.execute(select(Recommendation.status, func.count())
                                                     .join(Event, Event.event_id == Recommendation.event_id)
                                                     .where(Event.data_class == REPLAY_CLASS)
                                                     .group_by(Recommendation.status)).all()),
        "alerts_per_day": {str(d): n for d, n in db.execute(select(day, func.count()).join(
            Event, Event.event_id == Alert.event_id).where(Event.data_class == REPLAY_CLASS,
                                                          Alert.status == "delivered").group_by(day)
                                                            .order_by(day.desc()).limit(14)).all()},
        "outcomes": dict(db.execute(select(Outcome.outcome, func.count()).join(
            Event, Event.event_id == Outcome.event_id).where(Event.data_class == REPLAY_CLASS)
                                    .group_by(Outcome.outcome)).all()),
        "note": ("Late rates come from historical benchmark labels, not live deliveries." if REPLAY_CLASS == "real_historical_benchmark"
                 else "Figures use synthetic test records and are not real shipment outcomes."),
    }
