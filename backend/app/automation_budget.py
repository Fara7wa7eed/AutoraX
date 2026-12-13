"""Conservative backend starts and administrator-reconciled Cloud usage."""
import math
from datetime import datetime, timezone

from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import case, insert, select, update
from sqlalchemy.exc import IntegrityError

from .config import settings
from .db import SessionLocal
from .errors import ApiError
from .models import automation_trial_budget as budget


class TrialSnapshot(BaseModel):
    expires_at: AwareDatetime
    operations: int = Field(ge=0, le=1000)
    testing: int = Field(ge=0, le=1000)
    emergency: int = Field(ge=0, le=1000)
    scheduled_remaining: int = Field(ge=0, le=56)
    reconciled_reservations: int = Field(0, ge=0, le=1000)


def now():
    return datetime.now(timezone.utc)


def report(db):
    row = db.execute(select(budget).where(budget.c.id == 1)).mappings().first()
    if not row:
        return {"configured": False, "guard_enabled": settings.require_production_config}
    expiry = datetime.fromisoformat(row["expires_at"])
    confirmed = row["operations"] + row["testing"] + row["emergency"]
    return {"configured": True, "guard_enabled": settings.require_production_config,
            "expires_at": expiry, "days_remaining": max(0, math.ceil((expiry - now()).total_seconds() / 86400)),
            "confirmed_used": confirmed, "remaining": 1000 - confirmed, "reserved": row["reserved"],
            "scheduled_remaining": row["scheduled_remaining"],
            "testing_remaining": max(0, 300 - row["testing"]),
            "emergency_remaining": max(0, 100 - row["emergency"])}


def reconcile(db, snapshot):
    total = snapshot.operations + snapshot.testing + snapshot.emergency
    if total > 1000:
        raise ApiError(422, "invalid_usage", "Combined Cloud usage exceeds the trial allowance.")
    row = db.execute(select(budget).where(budget.c.id == 1).with_for_update()).mappings().first()
    reserved = row["reserved"] if row else 0
    if snapshot.reconciled_reservations > reserved:
        raise ApiError(409, "invalid_reservations", "Reconcile only existing reservations.")
    if row and total < row["operations"] + row["testing"] + row["emergency"]:
        raise ApiError(409, "usage_went_backwards", "The Cloud counter cannot go backwards during this trial.")
    values = snapshot.model_dump(exclude={"reconciled_reservations"})
    values.update(expires_at=snapshot.expires_at.astimezone(timezone.utc).isoformat(),
                  reserved=reserved - snapshot.reconciled_reservations)
    try:
        if row:
            result = db.execute(update(budget).where(budget.c.id == 1, budget.c.reserved == reserved).values(**values))
            if result.rowcount != 1:
                raise ApiError(409, "budget_changed", "The budget changed while saving. Refresh and reconcile again.")
        else:
            db.execute(insert(budget).values(id=1, **values))
        db.commit()
    except IntegrityError as exc:
        raise ApiError(409, "budget_changed", "A trial snapshot was saved concurrently.") from exc
    return report(db)


def reserve(starts):
    if not settings.require_production_config:
        return True
    # One conditional write serializes concurrent requests without holding a lock over network I/O.
    with SessionLocal.begin() as db:
        projected = budget.c.reserved + budget.c.scheduled_remaining + starts
        total_used = budget.c.operations + budget.c.testing + budget.c.emergency
        result = db.execute(update(budget).where(
            budget.c.id == 1, budget.c.expires_at > now().isoformat(),
            budget.c.operations + projected <= 600,
            total_used + projected + case((budget.c.emergency < 100, 100 - budget.c.emergency), else_=0) <= 1000,
        ).values(reserved=budget.c.reserved + starts))
        return result.rowcount == 1
