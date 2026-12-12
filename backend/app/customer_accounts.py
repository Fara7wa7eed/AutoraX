"""Named customer access. Private order codes remain separately supported."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .errors import ApiError
from .models import customer_accounts as accounts, customer_orders as ownership, customer_sessions as sessions, tracking
from .routers.ops import require_admin

router = APIRouter(tags=["Customer accounts"])


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


class Login(BaseModel):
    login: str = Field(min_length=3,max_length=120,pattern=r"^[A-Za-z0-9_.@+-]+$")
    password: str = Field(min_length=12,max_length=128)


class Assignment(BaseModel):
    event_ids: list[str] = Field(min_length=1,max_length=50)


@router.post("/v1/dispatch/customers", dependencies=[Depends(require_admin)], status_code=201)
def provision(body: Login, db: Session=Depends(get_db)):
    customer_id = str(uuid4())
    salt = secrets.token_hex(16)
    try:
        db.execute(insert(accounts).values(customer_id=customer_id, login=body.login.lower(),
                                           password_hash=salt+":"+password_hash(body.password,salt)))
        db.commit()
    except IntegrityError:
        raise ApiError(409,"customer_exists","This login is already registered.")
    return {"customer_id":customer_id,"login":body.login.lower()}


@router.put("/v1/dispatch/customers/{customer_id}/orders", dependencies=[Depends(require_admin)])
def assign(customer_id: str, body: Assignment, db: Session=Depends(get_db)):
    if db.scalar(select(accounts.c.customer_id).where(accounts.c.customer_id==customer_id)) is None:
        raise ApiError(404,"customer_missing","Customer unavailable.")
    for eid in dict.fromkeys(body.event_ids):
        if db.scalar(select(tracking.c.event_id).where(tracking.c.event_id==eid)) is None:
            raise ApiError(404,"order_missing","Create a tracking record before assigning this order.")
        saved=db.scalar(select(ownership.c.customer_id).where(ownership.c.event_id==eid))
        if saved == customer_id:
            continue
        if saved is not None:
            raise ApiError(409,"already_assigned","Order already belongs to another customer.")
        try:
            db.execute(insert(ownership).values(event_id=eid,customer_id=customer_id))
        except IntegrityError:
            raise ApiError(409,"assignment_conflict","Order ownership changed. Refresh and retry.")
    db.commit()
    return {"assigned":len(set(body.event_ids))}


def identity(db, token):
    if not token or len(token)>128:
        raise ApiError(401,"customer_session","Sign in to access your orders.")
    customer_id=db.scalar(select(sessions.c.customer_id).where(
        sessions.c.token_hash==digest(token),sessions.c.expires_at>now()))
    if customer_id is None:
        raise ApiError(401,"customer_session","Sign in to access your orders.")
    return customer_id


def owned_row(db, token, event_id):
    customer_id=identity(db,token)
    row=db.execute(select(tracking).join(ownership,ownership.c.event_id==tracking.c.event_id)
                   .where(ownership.c.customer_id==customer_id,tracking.c.event_id==event_id)).mappings().first()
    if row is None:
        raise ApiError(404,"order_unavailable","Order unavailable.")
    return row


@router.post("/v1/customer/session")
def sign_in(body:Login, db:Session=Depends(get_db)):
    row=db.execute(select(accounts).where(accounts.c.login==body.login.lower())).mappings().first()
    salt, expected=(row["password_hash"] if row else "0"*32+":"+"0"*128).split(":")
    if not hmac.compare_digest(password_hash(body.password,salt),expected) or row is None:
        raise ApiError(401,"login","The username or password is incorrect.")
    return issue_session(db, row["customer_id"])


@router.post("/v1/customer/demo-session")
def start_demo_session(db: Session = Depends(get_db)):
    if settings.autorax_mode != "competition_demo":
        raise ApiError(404, "demo_unavailable", "Demo access is unavailable.")
    from .competition_demo import CUSTOMER_ID
    from .tracking import customer

    session = issue_session(db, CUSTOMER_ID)
    rows = db.execute(select(tracking).join(ownership, ownership.c.event_id == tracking.c.event_id)
                      .where(ownership.c.customer_id == CUSTOMER_ID).order_by(tracking.c.reference)).mappings()
    return {**session, "orders": [{"event_id": row["event_id"], "parcel": customer(row, db)} for row in rows]}


def issue_session(db, customer_id):
    raw=secrets.token_urlsafe(32)
    expires=(datetime.now(timezone.utc)+timedelta(hours=8)).isoformat()
    db.execute(delete(sessions).where(sessions.c.expires_at<=now()))
    db.execute(insert(sessions).values(token_hash=digest(raw),customer_id=customer_id,expires_at=expires))
    db.commit()
    return {"session":raw,"expires_at":expires}


@router.delete("/v1/customer/session")
def sign_out(x_customer_session:str=Header(""),db:Session=Depends(get_db)):
    identity(db,x_customer_session)
    db.execute(delete(sessions).where(sessions.c.token_hash==digest(x_customer_session)))
    db.commit()
    return {"status":"signed_out"}


@router.get("/v1/customer/orders")
def orders(x_customer_session:str=Header(""),db:Session=Depends(get_db)):
    customer_id=identity(db,x_customer_session)
    rows=db.execute(select(tracking.c.event_id,tracking.c.reference).join(ownership,
        ownership.c.event_id==tracking.c.event_id).where(ownership.c.customer_id==customer_id)
        .order_by(tracking.c.reference)).mappings()
    return {"items":[dict(row) for row in rows]}
