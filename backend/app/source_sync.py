"""Authenticated, idempotent operational movement adapter."""
import hmac
import json
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .errors import ApiError
from .models import notices, source_movements, tracking
from .routers.ops import require_admin
from .tracking import Movement, digest, move

router = APIRouter(tags=["Checkpoint synchronization"])
STAGE_SOURCES = {"Factory":"factory", "Storage in":"warehouse", "Storage out":"warehouse",
                 "Shipping":"carrier", "Market":"market", "Delivered":"carrier"}


class SourceScan(BaseModel):
    source: Literal["factory","warehouse","carrier","market"]
    external_id: str = Field(min_length=1,max_length=120)
    event_id: str = Field(min_length=1,max_length=80)
    occurred_at: AwareDatetime
    stage: Literal["Factory", "Storage in", "Storage out", "Shipping", "Market", "Delivered"]
    location: str = Field(min_length=1,max_length=100,pattern=r"\S")
    estimated_delivery: AwareDatetime | None = None
    inventory_units: int | None = Field(None,ge=0)
    capacity_units: int | None = Field(None,ge=0)
    incident_reference: str | None = Field(None,min_length=1,max_length=80)


def require_checkpoint_access(x_admin_token: str = Header(""), x_autorax_checkpoint_token: str = Header("")):
    if settings.autorax_mode != "competition_demo":
        token = settings.checkpoint_source_token
        if len(token) >= 32 and hmac.compare_digest(x_autorax_checkpoint_token.encode(), token.encode()):
            return
        require_admin(x_admin_token)
        return
    expected = settings.demo_checkpoint_token_digest
    if not expected or not hmac.compare_digest(digest(x_admin_token), expected):
        raise ApiError(401, "checkpoint_auth", "A checkpoint service credential is required.")


@router.post("/v1/dispatch/source-movements", dependencies=[Depends(require_checkpoint_access)])
def synchronize(scan: SourceScan, db: Session = Depends(get_db)):
    demo = settings.autorax_mode == "competition_demo"
    if demo and not scan.event_id.startswith("demo:"):
        raise ApiError(404, "no_tracking", "Demo order unavailable.")
    if STAGE_SOURCES[scan.stage] != scan.source:
        raise ApiError(422,"stage_source","This source cannot confirm that checkpoint.")
    if scan.inventory_units is not None and scan.source != "warehouse":
        raise ApiError(422,"inventory_source","Inventory requires a warehouse record.")
    occurred = scan.occurred_at.astimezone(timezone.utc)
    if occurred > datetime.now(timezone.utc):
        raise ApiError(422,"future_scan","Checkpoint time is in the future.")
    payload = scan.model_dump(mode="json")
    payload["occurred_at"] = occurred.isoformat(timespec="microseconds")
    if scan.estimated_delivery:
        payload["estimated_delivery"] = scan.estimated_delivery.astimezone(timezone.utc).isoformat()
    serialized = json.dumps(payload, sort_keys=True)
    fingerprint = digest(serialized)
    key = (source_movements.c.source == scan.source, source_movements.c.external_id == scan.external_id)
    row = db.execute(select(tracking).where(tracking.c.event_id == scan.event_id).with_for_update()).mappings().first()
    if row is None:
        raise ApiError(404,"no_tracking","The operational order needs an initial tracking record.")
    existing = db.execute(select(source_movements).where(*key)).mappings().first()
    if existing:
        if existing["payload_hash"] != fingerprint:
            raise ApiError(409,"external_id_reused","This source identifier already has different data.")
        return {"status":"duplicate","version":existing["tracking_version"]}
    latest = db.scalar(select(source_movements.c.occurred_at).where(source_movements.c.event_id==scan.event_id)
                       .order_by(source_movements.c.occurred_at.desc()).limit(1))
    if latest and occurred <= datetime.fromisoformat(latest):
        raise ApiError(409,"stale_scan","A newer source checkpoint is already recorded.")
    try:
        with db.begin_nested():
            db.execute(insert(source_movements).values(source=scan.source, external_id=scan.external_id,
                event_id=scan.event_id, occurred_at=payload["occurred_at"],payload_hash=fingerprint,
                payload=serialized,tracking_version=row["version"]+1))
            result = move(scan.event_id, Movement(stage=scan.stage, location=scan.location,
                due=scan.estimated_delivery or datetime.fromisoformat(row["due"]),strategy=row["strategy"],
                message=f"Source checkpoint recorded · {scan.stage} · {scan.location} · {occurred.isoformat()}",
                version=row["version"],email=None if demo else row["email"]), db, commit=False)
    except IntegrityError:
        existing = db.execute(select(source_movements).where(*key)).mappings().first()
        if existing and existing["payload_hash"] == fingerprint:
            return {"status":"duplicate","version":existing["tracking_version"]}
        raise ApiError(409,"source_conflict","A concurrent source update was received.")
    db.commit()
    return {"status":"accepted","version":result["version"],"mail":result["mail"]}

@router.get("/v1/dispatch/performance", dependencies=[Depends(require_admin)])
def operational_performance(db: Session = Depends(get_db)):
    """Report recorded delivery times and source locations for operational orders."""
    from collections import Counter
    from datetime import timedelta
    from sqlalchemy import func
    from .models import Event, Recommendation

    from .tracking import dispatch_data_class

    current = datetime.now(timezone.utc)
    days = {(current.date() - timedelta(days=i)).isoformat(): 0 for i in reversed(range(14))}
    events = select(Event.event_id, Event.ingested_at).where(Event.data_class == dispatch_data_class)
    for eid, ingested in db.execute(events):
        day = (ingested.astimezone(timezone.utc) if ingested.tzinfo else ingested).date().isoformat()
        if day in days:
            days[day] += 1
    delivered = (select(notices.c.event_id, func.min(notices.c.at).label("recorded_at"))
                 .where(notices.c.stage=="Delivered").group_by(notices.c.event_id).subquery())
    rows = db.execute(select(tracking.c.promised_at, tracking.c.promise_source, delivered.c.recorded_at)
        .join(Event, Event.event_id==tracking.c.event_id)
        .outerjoin(delivered, delivered.c.event_id==tracking.c.event_id)
        .where(Event.data_class==dispatch_data_class, tracking.c.stage=="Delivered"))
    on_time = late = unknown = 0
    total_delay = 0.0
    for promised, source, recorded in rows:
        if not promised or not recorded or source != "operator":
            unknown += 1
            continue
        hours = (datetime.fromisoformat(recorded)-datetime.fromisoformat(promised)).total_seconds()/3600
        if hours > 0:
            late += 1
            total_delay += hours
        else:
            on_time += 1
    latest = func.row_number().over(partition_by=(source_movements.c.event_id,source_movements.c.source),
                                   order_by=source_movements.c.occurred_at.desc())
    by_source = select(source_movements.c.source, source_movements.c.payload, latest.label("rank")).subquery()
    facilities = Counter((source,json.loads(payload)["location"]) for source,payload in
                         db.execute(select(by_source.c.source,by_source.c.payload).where(by_source.c.rank==1)))
    pending = db.scalar(select(func.count()).select_from(Recommendation).join(Event, Event.event_id==Recommendation.event_id)
                       .where(Event.data_class==dispatch_data_class,Recommendation.status=="pending_review"))
    return {"daily_intake":[{"day":day,"orders":count} for day,count in days.items()],
            "delivery":{"on_time":on_time,"late":late,"insufficient_evidence":unknown,
                        "average_late_hours":round(total_delay/late,1) if late else None},
            "pending_approvals":pending,
            "source_locations":[{"source":source,"location":location,"orders":count}
                                for (source,location),count in facilities.most_common(30)]}

