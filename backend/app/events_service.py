import hashlib
import json

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .errors import ApiError
from .models import Event
from .schemas import EVENT_CONTRACT_VERSION, EventIn


def payload_hash(ev: EventIn) -> str:
    body = ev.model_dump(mode="json")
    if body["order_metadata"] is None:
        del body["order_metadata"]  # Preserve hashes of existing records and CSV replay IDs.
    elif body["order_metadata"].get("upstream_event_ids") is None:
        body["order_metadata"].pop("upstream_event_ids", None)
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def ingest_event(db: Session, ev: EventIn, status: str = "pending", reason: str | None = None) -> tuple[Event, bool]:
    """Idempotent insert. Same id + same payload -> existing row; same id + different payload -> 409."""
    h = payload_hash(ev)

    existing = db.get(Event, ev.event_id)
    if existing is not None:
        if existing.payload_hash != h:
            raise ApiError(409, "event_payload_mismatch",
                           "event_id already stored with a different payload", {"event_id": ev.event_id})
        return existing, False

    same_source = db.scalar(select(Event).where(Event.source_dataset == ev.source_dataset,
                                                Event.source_record_id == ev.source_record_id))
    if same_source is not None:
        raise ApiError(409, "source_record_conflict", "source record already stored under another event_id",
                       {"event_id": same_source.event_id})

    row = Event(**ev.model_dump(), schema_version=EVENT_CONTRACT_VERSION, payload_hash=h, status=status,
                status_reason=reason)
    try:
        # Savepoint: losing a race rolls back only this insert, not the caller's transaction.
        with db.begin_nested():
            db.add(row)
    except IntegrityError:
        winner = db.get(Event, ev.event_id, populate_existing=True)
        if winner is not None and winner.payload_hash == h:
            return winner, False
        raise ApiError(409, "event_conflict", "concurrent insert with a different payload or source record",
                       {"event_id": ev.event_id})
    return row, True
