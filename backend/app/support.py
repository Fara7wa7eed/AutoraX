"""Customer-confirmed support escalation, with operator acknowledgement."""
from uuid import uuid4

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .errors import ApiError
from .models import customer_support as tickets, tracking
from .routers.ops import require_admin
from .tracking import customer_row, digest, now

router = APIRouter(tags=["Customer support"])


class SupportIn(BaseModel):
    message: str = Field(min_length=1,max_length=600,pattern=r"\S")


@router.post("/v1/customer/support", status_code=201)
def create(body:SupportIn, row=Depends(customer_row), db:Session=Depends(get_db)):
    event_id = row["event_id"]
    message = body.message.strip()
    key = digest(event_id + "\0" + message)
    query = select(tickets.c.ticket_id,tickets.c.status).where(tickets.c.dedupe_key==key)
    previous = db.execute(query).mappings().first()
    if previous:
        return dict(previous)
    try:
        with db.begin_nested():
            row = db.execute(insert(tickets).values(ticket_id=str(uuid4()), event_id=event_id,
                dedupe_key=key,message=message,status="open",created_at=now().isoformat())
                .returning(tickets.c.ticket_id,tickets.c.status)).mappings().one()
    except IntegrityError:
        row = db.execute(query).mappings().one()
    db.commit()
    return dict(row)


@router.get("/v1/customer/support")
def list_customer_tickets(row=Depends(customer_row), db: Session = Depends(get_db)):
    """Return support requests created for the authenticated customer's authorized order."""
    rows = db.execute(
        select(tickets.c.ticket_id, tickets.c.event_id, tickets.c.message, tickets.c.status, tickets.c.created_at)
        .where(tickets.c.event_id == row["event_id"])
        .order_by(tickets.c.created_at.desc())
        .limit(50)
    ).mappings().all()
    return {"items": [dict(item) for item in rows]}


@router.get("/v1/dispatch/support", dependencies=[Depends(require_admin)])
def queue(db:Session=Depends(get_db)):
    return db.execute(select(tickets.c.ticket_id,tickets.c.message,tickets.c.created_at,tickets.c.event_id,
        tracking.c.reference).join(tracking,tracking.c.event_id==tickets.c.event_id)
        .where(tickets.c.status=="open").order_by(tickets.c.created_at).limit(100)).mappings().all()


@router.post("/v1/dispatch/support/{ticket_id}/ack", dependencies=[Depends(require_admin)])
def acknowledge(ticket_id:str,db:Session=Depends(get_db)):
    changed=db.execute(update(tickets).where(tickets.c.ticket_id==ticket_id,tickets.c.status=="open")
                      .values(status="acknowledged"))
    if not changed.rowcount and db.scalar(select(tickets.c.status).where(tickets.c.ticket_id==ticket_id))!="acknowledged":
        raise ApiError(404,"ticket_missing","Support case unavailable.")
    db.commit()
    return {"status":"acknowledged"}
