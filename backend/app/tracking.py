"""Order-specific tracking, customer notices and read-only question routing."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Header
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import and_, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .errors import ApiError
from .models import Event, Prediction, tracking, notices
from .operational_priority import RULE_VERSION, classify, provenance
from .predictor import get_predictor
from .routers.ops import require_admin

router = APIRouter(tags=["Order tracking"])
stages = ["Factory", "Storage in", "Storage out", "Shipping", "Market", "Delivered"]
admin = [Depends(require_admin)]
dispatch_data_class = "synthetic_test" if settings.autorax_mode == "competition_demo" else "operational_input"
DEMO_DATASET = "autorax_synthetic_demonstration_v1"


def demonstration_order(event):
    return event.data_class == "synthetic_test" and event.source_dataset == DEMO_DATASET


def dispatch_orders_scope():
    criteria = Event.data_class == dispatch_data_class
    if settings.autorax_mode != "competition_demo":
        criteria = or_(criteria, and_(Event.data_class == "synthetic_test", Event.source_dataset == DEMO_DATASET))
    return criteria


def now():
    return datetime.now(timezone.utc)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Movement(BaseModel):
    stage: Literal["Factory", "Storage in", "Storage out", "Shipping", "Market", "Delivered"]
    location: str = Field(min_length=1, max_length=100, pattern=r"\S")
    due: AwareDatetime
    strategy: Literal["Monitor", "Prioritize packing", "Expedite shipping", "Arrange pickup"]
    message: str = Field(min_length=1, max_length=400, pattern=r"\S")
    version: int = Field(ge=0)
    email: str | None = Field(None, max_length=254, pattern=r"^[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def visible(row):
    promised_at = row["promised_at"] or row["due"]
    return {**{key:row[key] for key in ("reference","stage","location","due","strategy","version")},
            "promised_at": promised_at, "promise_provenance": provenance(row),
            "late": row["stage"] != "Delivered" and datetime.fromisoformat(promised_at) < now(), "stages": stages}


@router.get("/v1/dispatch/orders", dependencies=admin)
def orders(db: Session = Depends(get_db)):
    latest = select(Prediction.risk_score).where(Prediction.event_id == Event.event_id).order_by(
        Prediction.created_at.desc(), Prediction.prediction_id.desc()).limit(1).correlate(Event).scalar_subquery()
    query = (select(Event.event_id.label("key"), Event.source_record_id, Event.features, Event.data_class, latest.label("score"), tracking)
             .select_from(Event).outerjoin(tracking, tracking.c.event_id == Event.event_id)
             .where(dispatch_orders_scope()).order_by(Event.ingested_at.desc()))
    result = []
    for row in db.execute(query).mappings():
        tier = get_predictor().tier(row["score"], row["features"]["shipping_mode"]) if row["score"] is not None else "Unscored"
        info = visible(row) if row["version"] else {"reference":row["source_record_id"], "version":0}
        priority, reason = classify(row if row["version"] else None)
        result.append({**info, "priority":priority, "priority_reason":reason, "priority_rule":RULE_VERSION, "id":row["key"], "tier":tier, "risk_score":row["score"], "data_class":row["data_class"], "email":row["email"]})
    return result


@router.put("/v1/dispatch/orders/{eid}", dependencies=admin)
def submit_movement(eid: str, body: Movement, db: Session = Depends(get_db)):
    if settings.autorax_mode == "competition_demo" and body.email:
        raise ApiError(422, "demo_email", "Use a board-only update in the competition demo.")
    return move(eid, body, db)


def move(eid: str, body: Movement, db: Session, *, commit: bool = True):
    event = db.get(Event,eid)
    if not event or (event.data_class != dispatch_data_class and not demonstration_order(event)):
        raise ApiError(404,"missing","Operational order unavailable.")
    if demonstration_order(event) and body.email:
        raise ApiError(422, "demo_email", "Synthetic fixtures allow message-board updates only.")
    old = db.execute(select(tracking).where(tracking.c.event_id == eid)).mappings().first()
    conflict = ApiError(409,"stale","Order changed. Reload before saving.")
    if (old["version"] if old else 0) != body.version:
        raise conflict
    if old and stages.index(body.stage) < stages.index(old["stage"]):
        raise ApiError(409,"sequence","A shipment cannot return to an earlier checkpoint.")
    values = dict(stage=body.stage, location=body.location.strip(), due=body.due.astimezone(timezone.utc).isoformat(),
                  strategy=body.strategy, email=body.email, version=body.version+1)
    key = None
    if old and all(old[k]==v for k,v in values.items() if k!="version"):
        last = db.scalar(select(notices.c.message).where(notices.c.event_id==eid).order_by(notices.c.at.desc()).limit(1))
        if last == body.message:
            raise ApiError(409,"unchanged","Nothing changed.")
    if old:
        if old["email"] != body.email:
            key = secrets.token_urlsafe(32)
            values["token"] = digest(key)
            db.execute(update(notices).where(notices.c.event_id==eid, notices.c.state=="pending").values(state="cancelled"))
        changed = db.execute(update(tracking).where(tracking.c.event_id==eid, tracking.c.version==body.version).values(**values))
        if not changed.rowcount:
            raise conflict
    else:
        key = secrets.token_urlsafe(32)
        try:
            db.execute(insert(tracking).values(event_id=eid, reference=event.source_record_id,token=digest(key),promised_at=values["due"],promise_source="operator",**values))
        except IntegrityError:
            raise conflict
    state = "board only" if not body.email else "preview" if settings.autorax_mode=="local" else "pending"
    db.execute(insert(notices).values(id=str(uuid4()),event_id=eid,at=now().isoformat(),message=body.message,
        stage=body.stage,location=values["location"],due=values["due"],strategy=body.strategy,state=state))
    if commit:
        db.commit()
    return {"version":body.version+1,"access":key,"mail":state}


@router.post("/v1/dispatch/orders/{eid}/key", dependencies=admin)
def rotate(eid: str, db: Session = Depends(get_db)):
    key = secrets.token_urlsafe(32)
    if not db.execute(update(tracking).where(tracking.c.event_id==eid).values(token=digest(key))).rowcount:
        raise ApiError(404,"missing","Start tracking first.")
    db.commit()
    return {"access":key}


def history(db,eid):
    return [dict(row) for row in db.execute(select(notices.c.at,notices.c.message,notices.c.stage,
        notices.c.location,notices.c.due,notices.c.strategy).where(notices.c.event_id==eid)
        .order_by(notices.c.at.desc())).mappings()]


def customer_row(x_order_key: str = Header(""), x_customer_session: str = Header(""),
                 x_customer_order: str = Header(""), db: Session = Depends(get_db)):
    if x_customer_session:
        from .customer_accounts import owned_row
        return owned_row(db, x_customer_session, x_customer_order)
    row = db.execute(select(tracking).where(tracking.c.token==digest(x_order_key))).mappings().first()
    if not row:
        raise ApiError(401,"private","Enter a valid private tracking code.")
    return row


def customer(row=Depends(customer_row), db: Session=Depends(get_db)):
    return {**visible(row),"messages":history(db,row["event_id"])}


@router.get("/v1/customer/order")
def order(data=Depends(customer)):
    return data


class Question(BaseModel):
    question: str = Field(min_length=1,max_length=300)


@lru_cache(maxsize=1)
def intent_tools():
    from sklearn.feature_extraction.text import TfidfVectorizer
    examples = {
        "location":["where is my order now", "track my shipment", "current location", "فين طلبي", "الشحنة فين"],
        "time":["when will it arrive", "delivery date", "is it late", "expected arrival time", "هيوصل امتى"],
        "history":["what happened to my order", "why is it delayed", "show recent updates", "what changed", "ايه اللي حصل"],
        "plan":["what is the plan", "what are you doing", "recovery strategy", "next steps","خطة التوصيل"]}
    pairs = [(key,text) for key,items in examples.items() for text in items]
    model = TfidfVectorizer(analyzer="char_wb",ngram_range=(3,5))
    return model, model.fit_transform([text for _,text in pairs]), [key for key,_ in pairs]


@router.post("/v1/customer/ask")
def ask(body:Question, row=Depends(customer_row), data=Depends(customer), db: Session = Depends(get_db)):
    if settings.python_rag_enabled:
        from .rag.approved import answer as python_answer
        # customer_row has already resolved the authorized customer/order pair or private tracking credential.
        records = {key:data[key] for key in ("reference","stage","location","due","promised_at","late")}
        records["checkpoints"] = [{key:item[key] for key in ("at","stage","location")}
                                  for item in data["messages"][:5]]
        try:
            result = python_answer(db,body.question,"customer",records)
            return {**result,"source":next(iter(data["messages"]),{}).get("at"),"mode":"python_rag"}
        except ApiError:
            # The local tracking answer remains available during provider failures.
            if any("\u0600" <= c <= "\u06ff" for c in body.question):
                return {"answer":f'آخر حالة مسجلة: {data["stage"]} في {data["location"]}. موعد التسليم المتوقع: {data["due"]}.',
                        "source":next(iter(data["messages"]),{}).get("at"),"mode":"database"}
    if not settings.python_rag_enabled:
        from .rag.approved import answer as lexical_answer

        policy = lexical_answer(db, body.question, "customer", generate=False)
        if policy["citations"]:
            return {**policy, "source": next(iter(data["messages"]), {}).get("at"), "mode": "bm25"}
    model, matrix, tools = intent_tools()
    scores = (matrix @ model.transform([body.question]).T).toarray().ravel()
    tool = tools[scores.argmax()] if scores.max() >= .23 else "unknown"
    answers = {"location":f'Last recorded at {data["location"]} · {data["stage"]}.',
               "time":"Delivery recorded." if data["stage"]=="Delivered" else
                      ("Past the original promise. Latest estimate: " if data["late"] else "Latest estimate: ") + data["due"],
               "history":" ".join(item["message"] for item in data["messages"][:3]),
               "plan":"Recorded plan · "+data["strategy"],
               "unknown":"I can check your last location, delivery date, recent updates or recovery plan."}
    return {"answer":answers[tool],"source":next(iter(data["messages"]), {}).get("at")}


@router.get("/v1/dispatch/changes",dependencies=admin)
def changes(db:Session=Depends(get_db)):
    rows = db.execute(select(tracking.c.reference,notices.c.at,notices.c.stage,notices.c.location,
        notices.c.strategy,notices.c.state).select_from(notices.join(tracking,tracking.c.event_id==notices.c.event_id))
        .where(notices.c.at >= (now()-timedelta(days=1)).isoformat()).order_by(notices.c.at.desc())).mappings().all()
    return {"items":rows}
