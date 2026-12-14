"""Classify and replay sandbox dispatch failures without changing intervention identity."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import case, func, insert, select, update
from sqlalchemy.orm import Session

from .db import get_db
from .errors import ApiError
from .models import fulfillment_failures as failures, fulfillment_attempts as attempts, handoffs, Event, Recommendation
from .recovery import record
from .routers.ops import require_admin

router=APIRouter(prefix="/v1/recovery",tags=["recovery incidents"])


class FailureIn(BaseModel):
    attempt_id: UUID
    kind: Literal["temporary","invalid_request","acknowledgement_unknown"]


@router.post("/handoffs/{iid}/sandbox-failure",dependencies=[Depends(require_admin)])
def fail(iid: str, body: FailureIn, db: Session=Depends(get_db)):
    # The conditional update claims this transition on SQLite and PostgreSQL.
    rid=db.scalar(update(handoffs).where(handoffs.c.intervention_id==iid,handoffs.c.state=="queued")
        .values(state="retry_wait").returning(handoffs.c.recommendation_id))
    previous=db.execute(select(failures).where(failures.c.intervention_id==iid)).mappings().first()
    seen=db.scalar(select(attempts.c.attempt_number).where(attempts.c.intervention_id==iid,attempts.c.attempt_id==str(body.attempt_id)))
    if seen is not None:
        db.rollback()
        return {"attempts":seen,"duplicate":True}
    if not rid:
        raise ApiError(409,"dispatch_not_pending","This intervention is already acknowledged or awaiting recovery.")
    attempt=1+(previous["attempts"] if previous else 0)
    now=datetime.now(timezone.utc)
    retryable=body.kind=="temporary" and attempt<4
    state="retry_wait" if retryable else "reconcile" if body.kind=="acknowledgement_unknown" else "dead_letter"
    db.execute(update(handoffs).where(handoffs.c.intervention_id==iid).values(state=state))
    values=dict(attempts=attempt,last_attempt_id=str(body.attempt_id),kind=body.kind,updated_at=now,
                next_retry=now+timedelta(minutes=2**(attempt-1)) if retryable else None)
    if previous:
        db.execute(update(failures).where(failures.c.intervention_id==iid).values(**values))
    else:
        db.execute(insert(failures).values(intervention_id=iid,**values))
    db.execute(insert(attempts).values(intervention_id=iid,attempt_id=str(body.attempt_id),attempt_number=attempt))
    record(db,rid,"dispatch_"+state,"sandbox-adapter")
    db.commit()
    return {"attempts":attempt,"state":state,"duplicate":False}


@router.post("/retry-due",dependencies=[Depends(require_admin)])
def retry_due(db: Session=Depends(get_db)):
    # A queued retry reserves its lane until acknowledgement, even across repeated sweeps.
    region = Event.features["order_region"].as_string()
    mode = Event.features["shipping_mode"].as_string()
    missing = (func.coalesce(func.trim(region), "") == "") | (func.coalesce(func.trim(mode), "") == "")
    lane = (Event.data_class, Event.source_dataset, region, mode, case((missing, Event.event_id)))
    priority = case((handoffs.c.state == "queued", 0), else_=1)
    position = func.row_number().over(partition_by=lane, order_by=(
        priority, failures.c.next_retry, failures.c.intervention_id))
    ranked = (select(failures.c.intervention_id, position.label("position"))
              .select_from(failures.join(handoffs)
                           .join(Recommendation, Recommendation.recommendation_id == handoffs.c.recommendation_id)
                           .join(Event, Event.event_id == Recommendation.event_id))
              .where(handoffs.c.state.in_(["queued", "retry_wait"]),
                     failures.c.next_retry <= datetime.now(timezone.utc)).subquery())
    due = select(ranked.c.intervention_id).where(ranked.c.position == 1)
    rows=db.scalars(update(handoffs).where(handoffs.c.state=="retry_wait",handoffs.c.intervention_id.in_(due))
        .values(state="queued").returning(handoffs.c.recommendation_id)).all()
    for rid in rows:
        record(db,rid,"scheduled_retry","WF-21")
    db.commit()
    return {"queued":len(rows)}


@router.post("/handoffs/{iid}/retry",dependencies=[Depends(require_admin)])
def retry(iid: str, db: Session=Depends(get_db)):
    rid=db.scalar(update(handoffs).where(handoffs.c.intervention_id==iid,
        handoffs.c.state.in_(["dead_letter","retry_wait"])).values(state="queued").returning(handoffs.c.recommendation_id))
    if not rid:
        raise ApiError(409,"retry_unavailable","Only retryable or dead-letter interventions accept manual retries.")
    record(db,rid,"manual_retry","administrator")
    db.commit()
    return {"intervention_id":iid,"state":"queued"}


OPEN_STATES = ("retry_wait", "dead_letter", "reconcile")


@router.get("/incidents",dependencies=[Depends(require_admin)])
def incidents(db: Session=Depends(get_db)):
    return incident_records(db)


def incident_records(db, event_id=None):
    query = (select(Recommendation.event_id,handoffs.c.intervention_id,handoffs.c.state,
        failures.c.kind,failures.c.attempts,failures.c.updated_at,failures.c.next_retry)
        .select_from(failures.join(handoffs).join(Recommendation,Recommendation.recommendation_id==handoffs.c.recommendation_id))
        .where(handoffs.c.state.in_(OPEN_STATES)).order_by(failures.c.updated_at.desc()))
    if event_id is not None:
        query = query.where(Recommendation.event_id == event_id)
    return db.execute(query.limit(8 if event_id is not None else 200)).mappings().all()


@router.get("/exposure-groups", dependencies=[Depends(require_admin)])
def exposure_groups(db: Session = Depends(get_db)):
    """Shared exposure among open dispatch incidents, partitioned by dataset and data class."""
    region = Event.features["order_region"].as_string()
    mode = Event.features["shipping_mode"].as_string()
    shipments = func.count(func.distinct(Event.event_id))
    scope = (Event.data_class, Event.source_dataset, region, mode)
    query = (select(Event.data_class, Event.source_dataset, region.label("region"), mode.label("shipping_mode"),
                    shipments.label("shipments"), func.count().label("interventions"))
             .select_from(failures.join(handoffs)
                          .join(Recommendation, Recommendation.recommendation_id == handoffs.c.recommendation_id)
                          .join(Event, Event.event_id == Recommendation.event_id))
             .where(handoffs.c.state.in_(OPEN_STATES), func.trim(region) != "", func.trim(mode) != "")
             .group_by(*scope).having(shipments >= 2)
             .order_by(shipments.desc(), *scope))
    groups = db.execute(query).mappings().all()
    return {"group_count": len(groups), "groups": groups}
