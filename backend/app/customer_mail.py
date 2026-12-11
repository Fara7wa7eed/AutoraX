"""Transactional customer mail reservations and provider reconciliation."""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .errors import ApiError
from .models import notices, tracking
from .routers.ops import require_admin
from .tracking import digest

router = APIRouter(prefix="/v1/dispatch/mail", tags=["Customer mail"], dependencies=[Depends(require_admin)])
CLAIM_SECONDS = 300
MAX_ATTEMPTS = 4


def utc_stamp():
    return datetime.now(timezone.utc)


def stamp(value):
    return value.isoformat(timespec="microseconds")


def expire_claims(db, timestamp):
    db.execute(update(notices).where(notices.c.state == "sending",
        or_(notices.c.mail_claim_expires_at.is_(None), notices.c.mail_claim_expires_at <= timestamp))
        .values(state="reconcile", mail_resolution="Send acceptance is unknown after claim expiry."))


class Confirmation(BaseModel):
    claim_token: str = Field(min_length=32, max_length=64)
    provider_id: str = Field(min_length=1, max_length=128, pattern=r"\S")


class Failure(BaseModel):
    claim_token: str = Field(min_length=32, max_length=64)


class Reconciliation(BaseModel):
    disposition: Literal["accepted", "confirmed_unsent", "cancelled"]
    evidence: str = Field(min_length=1, max_length=500, pattern=r"\S")
    provider_id: str | None = Field(default=None, min_length=1, max_length=128, pattern=r"\S")


@router.post("/claim")
def claim(db: Session = Depends(get_db)):
    if settings.autorax_mode != "standard":
        return []
    time = utc_stamp()
    timestamp = stamp(time)
    expire_claims(db, timestamp)
    due = or_(notices.c.mail_next_attempt_at.is_(None), notices.c.mail_next_attempt_at <= timestamp)
    candidate = select(notices.c.id).where(notices.c.state == "pending", due).order_by(
        notices.c.at, notices.c.id).limit(1).scalar_subquery()
    claim_token = secrets.token_urlsafe(32)
    row = db.execute(update(notices).where(notices.c.id == candidate, notices.c.state == "pending", due)
        .values(state="sending", mail_claim_token=claim_token, mail_claim_expires_at=stamp(time+timedelta(seconds=CLAIM_SECONDS)),
                mail_attempt=func.coalesce(notices.c.mail_attempt,0)+1, mail_next_attempt_at=None)
        .returning(*notices.c)).mappings().first()
    if row is None:
        db.commit()
        return []
    order = db.execute(select(tracking.c.reference,tracking.c.email)
                       .where(tracking.c.event_id == row["event_id"]).with_for_update()).mappings().first()
    if not order or not order["email"]:
        db.execute(update(notices).where(notices.c.id == row["id"]).values(state="cancelled",
            mail_resolution="No active recipient."))
        db.commit()
        return []
    db.execute(update(notices).where(notices.c.id == row["id"])
               .values(mail_recipient_hash=digest(order["email"])))
    db.commit()
    return [{"id":row["id"],"claim_token":claim_token,"to":order["email"],"subject":"AutoraX delivery update",
             "text":f'Order {order["reference"]}\n{row["stage"]} · {row["location"]}\n{row["message"]}\n'
                    f'Plan: {row["strategy"]}\nLatest estimate: {row["due"]}'}]


@router.post("/{notice_id}/confirm")
def confirm(notice_id: str, body: Confirmation, db: Session = Depends(get_db)):
    match = (notices.c.id == notice_id, notices.c.mail_claim_token == body.claim_token)
    changed = db.execute(update(notices).where(*match, notices.c.state.in_(("sending","reconcile")))
        .values(state="sent",mail_provider_id=body.provider_id,mail_claim_expires_at=None))
    if not changed.rowcount and not db.scalar(select(notices.c.id).where(*match,
            notices.c.state == "sent", notices.c.mail_provider_id == body.provider_id)):
        raise ApiError(409,"mail_claim","No matching mail claim and provider receipt.")
    db.commit()
    return {"status":"sent"}


@router.post("/{notice_id}/uncertain")
def uncertain(notice_id: str, body: Failure, db: Session = Depends(get_db)):
    match = (notices.c.id == notice_id, notices.c.mail_claim_token == body.claim_token)
    changed = db.execute(update(notices).where(*match,notices.c.state == "sending")
        .values(state="reconcile",mail_resolution="The provider response did not establish delivery."))
    if not changed.rowcount and not db.scalar(select(notices.c.id).where(*match,notices.c.state == "reconcile")):
        raise ApiError(409,"mail_claim","No matching unresolved mail claim.")
    db.commit()
    return {"status":"reconcile"}


@router.get("/reconciliation")
def reconciliation(limit: int = Query(100,ge=1,le=100), db: Session = Depends(get_db)):
    expire_claims(db, stamp(utc_stamp()))
    rows = db.execute(select(notices.c.id, notices.c.at, notices.c.state, notices.c.mail_attempt,
        notices.c.mail_resolution, tracking.c.reference)
        .outerjoin(tracking, tracking.c.event_id == notices.c.event_id)
        .where(notices.c.state.in_(("reconcile","dead_letter")))
        .order_by(notices.c.at,notices.c.id).limit(limit)).mappings().all()
    db.commit()
    return {"items":[dict(row) for row in rows]}


@router.post("/{notice_id}/reconcile")
def reconcile(notice_id: str, body: Reconciliation, db: Session = Depends(get_db)):
    row = db.execute(select(notices).where(notices.c.id == notice_id).with_for_update()).mappings().first()
    if row is None or row["state"] != "reconcile":
        raise ApiError(409,"mail_state","This notice does not need reconciliation.")
    attempts = row["mail_attempt"] or 0
    next_attempt = None
    if body.disposition == "accepted":
        if not body.provider_id:
            raise ApiError(422,"mail_receipt","Supply the provider receipt for acceptance.")
        state = "sent"
    elif body.disposition == "cancelled":
        state = "cancelled"
    else:
        email = db.scalar(select(tracking.c.email).where(tracking.c.event_id == row["event_id"]).with_for_update())
        if not email or digest(email) != row["mail_recipient_hash"]:
            raise ApiError(409,"recipient_changed","The original recipient cannot be verified. Cancel this notice.")
        state = "dead_letter" if attempts >= MAX_ATTEMPTS else "pending"
        if state == "pending":
            next_attempt = stamp(utc_stamp()+timedelta(seconds=30*2**max(attempts-1,0)))
    changed = db.execute(update(notices).where(notices.c.id == notice_id, notices.c.state == "reconcile",
        notices.c.mail_claim_token == row["mail_claim_token"]).values(state=state,
        mail_claim_token=None,mail_claim_expires_at=None,mail_next_attempt_at=next_attempt,
        mail_provider_id=body.provider_id if state == "sent" else None,mail_resolution=body.evidence))
    if not changed.rowcount:
        raise ApiError(409,"mail_state","The notice was reconciled by another operation.")
    db.commit()
    return {"status":state,"next_attempt_at":next_attempt}
