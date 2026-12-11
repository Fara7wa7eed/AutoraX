"""Exclusive expiring claims shared by all API workers."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .errors import ApiError
from .models import WorkerLease


def expiry(now):
    return now + timedelta(minutes=10)


def claim(db, resource):
    now = datetime.now(timezone.utc)
    owner = str(uuid4())
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    stmt = insert(WorkerLease).values(resource=resource, owner=owner, expires_at=expiry(now))
    claimed = db.scalar(stmt.on_conflict_do_update(index_elements=["resource"],
        set_={"owner": owner, "expires_at": expiry(now)}, where=WorkerLease.expires_at <= now).returning(WorkerLease.owner))
    db.commit()
    if claimed != owner:
        raise ApiError(409, "batch_in_progress", "Another worker holds this cursor.")
    return owner


def renew(db, resource, owner):
    now = datetime.now(timezone.utc)
    renewed = db.scalar(update(WorkerLease).where(WorkerLease.resource == resource,
        WorkerLease.owner == owner, WorkerLease.expires_at > now).values(expires_at=expiry(now)).returning(WorkerLease.owner))
    if renewed != owner:
        db.rollback()
        raise ApiError(409, "lease_lost", "This worker no longer owns the cursor.")


def release(db, resource, owner):
    db.rollback()
    db.execute(delete(WorkerLease).where(WorkerLease.resource == resource, WorkerLease.owner == owner))
    db.commit()
