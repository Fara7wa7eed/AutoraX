"""Incident coordination and read-only disruption simulation."""
import json
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .errors import ApiError
from .models import Event, Outcome, Recommendation, command, fulfillment_failures, handoffs, reviewers
from .routers.ops import require_admin

router = APIRouter(prefix="/v1/recovery/command", dependencies=[Depends(require_admin)])


@router.get("")
def board(db: Session = Depends(get_db)):
    rows = db.execute(select(Recommendation.event_id, handoffs.c.intervention_id, handoffs.c.state,
        command.c.owner, command.c.status, command.c.version, command.c.history)
        .select_from(fulfillment_failures.join(handoffs).join(Recommendation,
            Recommendation.recommendation_id == handoffs.c.recommendation_id)
            .outerjoin(command, command.c.intervention_id == handoffs.c.intervention_id))
        .order_by(fulfillment_failures.c.updated_at.desc())).mappings()
    return [{**row, "history": json.loads(row["history"] or "[]")} for row in rows]


class Change(BaseModel):
    owner: str = Field(min_length=1, max_length=120)
    status: Literal["assigned", "escalated", "resolved"]
    note: str = Field(min_length=1, max_length=500, pattern=r"\S")
    version: int = Field(ge=0)


@router.post("/{iid}")
def change(iid: str, body: Change, db: Session = Depends(get_db)):
    state = db.scalar(select(handoffs.c.state).select_from(fulfillment_failures.join(handoffs))
                      .where(handoffs.c.intervention_id == iid).with_for_update())
    if not state:
        raise ApiError(404, "missing", "Unknown incident.")
    if not db.scalar(select(reviewers.c.reviewer_id).where(reviewers.c.reviewer_id == body.owner)):
        raise ApiError(422, "owner", "Choose an enrolled reviewer.")
    if body.status == "resolved" and state not in ("acknowledged", "closed"):
        raise ApiError(409, "receipt", "A sandbox receipt is required before resolution.")
    current = db.execute(select(command).where(command.c.intervention_id == iid)).mappings().first()
    conflict = ApiError(409, "changed", "Incident changed. Refresh and review its history.")
    if body.version != (current["version"] if current else 0) or (current and current["status"] == "resolved"):
        raise conflict
    history = json.loads(current["history"]) if current else []
    history.append(dict(at=datetime.now(timezone.utc).isoformat(), **body.model_dump()))
    values = dict(owner=body.owner, status=body.status, version=body.version+1, history=json.dumps(history))
    if current:
        result = db.execute(update(command).where(command.c.intervention_id == iid,
                            command.c.version == body.version).values(**values))
        if not result.rowcount:
            raise conflict
    else:
        try:
            db.execute(insert(command).values(intervention_id=iid, **values))
        except IntegrityError:
            db.rollback()
            raise conflict
    db.commit()
    return {"version": body.version+1}


def cascade(seed, rows):
    supplier = (seed.order_metadata or {}).get("supplier_id")
    children = defaultdict(list)
    direct = []
    for event_id, metadata in rows:
        metadata = metadata or {}
        if event_id == seed.event_id or (supplier and metadata.get("supplier_id") == supplier):
            direct.append(event_id)
        for parent in metadata.get("upstream_event_ids") or []:
            children[parent].append(event_id)
    pending = deque((key, 0, None) for key in sorted(direct))
    seen = set()
    result = []
    while pending:
        key, depth, parent = pending.popleft()
        if key in seen:
            continue
        seen.add(key)
        result.append(dict(event_id=key, depth=depth, parent=parent))
        pending.extend((child, depth+1, key) for child in sorted(children[key]))
    return result


@router.get("/{event_id}/impact")
def impact(event_id: str, db: Session = Depends(get_db)):
    seed = db.get(Event, event_id)
    if not seed:
        raise ApiError(404, "missing", "Shipment unavailable.")
    rows = db.execute(select(Event.event_id, Event.order_metadata).where(
        Event.source_dataset == seed.source_dataset, Event.data_class == seed.data_class,
        Event.status.not_in(["failed", "quarantined"]),
        ~select(Outcome.event_id).where(Outcome.event_id == Event.event_id,
            Outcome.outcome != "unresolved").exists()))
    return {"supplier": (seed.order_metadata or {}).get("supplier_id"), "links": cascade(seed, rows)}
