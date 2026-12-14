"""Named workspace access using the same password hashing as customer accounts."""
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .customer_accounts import Login, digest, now, password_hash
from .db import SessionLocal, get_db
from .errors import ApiError
from .models import operator_accounts as accounts
from .routers.ops import require_admin

router = APIRouter()


@router.post("/v1/workspace/operators", dependencies=[Depends(require_admin)], status_code=201)
def provision(body: Login, db: Session = Depends(get_db)):
    login = body.login.lower()
    salt = secrets.token_hex(16)
    try:
        db.execute(insert(accounts).values(login=login, password_hash=f"{salt}:{password_hash(body.password, salt)}"))
        db.commit()
    except IntegrityError as exc:
        raise ApiError(409, "operator_exists", "This operator login is already registered.") from exc
    return {"login": login}


@router.put("/v1/workspace/operator-password", dependencies=[Depends(require_admin)])
def rotate_password(body: Login, db: Session = Depends(get_db)):
    salt = secrets.token_hex(16)
    changed = db.execute(update(accounts).where(accounts.c.login == body.login.lower()).values(
        password_hash=f"{salt}:{password_hash(body.password, salt)}", session_hash=None, expires_at=None,
    ))
    if not changed.rowcount:
        raise ApiError(404, "operator_missing", "The operator account does not exist.")
    db.commit()
    return {"status": "rotated"}


@router.post("/v1/workspace/operator-session")
def sign_in(body: Login, db: Session = Depends(get_db)):
    login = body.login.lower()
    row = db.execute(select(accounts).where(accounts.c.login == login)).mappings().first()
    salt, expected = (row["password_hash"] if row else "0" * 32 + ":" + "0" * 128).split(":")
    if not hmac.compare_digest(password_hash(body.password, salt), expected) or row is None:
        raise ApiError(401, "operator_login", "The username or password is incorrect.")
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(hours=8)).isoformat()
    db.execute(update(accounts).where(accounts.c.login == login).values(session_hash=digest(token), expires_at=expires))
    db.commit()
    return {"session": token, "expires_at": expires}


def authenticated(token: str) -> bool:
    if len(token) != 43:
        return False
    with SessionLocal() as db:
        return db.scalar(select(accounts.c.login).where(
            accounts.c.session_hash == digest(token), accounts.c.expires_at > now())) is not None


@router.delete("/v1/workspace/operator-session")
def sign_out(authorization: str = Header(""), db: Session = Depends(get_db)):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() == "bearer" and len(token) == 43:
        db.execute(update(accounts).where(accounts.c.session_hash == digest(token)).values(session_hash=None, expires_at=None))
        db.commit()
    return {"status": "signed_out"}
