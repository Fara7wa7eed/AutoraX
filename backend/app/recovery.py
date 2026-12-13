"""Transactional case assignment, scoped reviewer credentials and a sandbox fulfillment ledger."""
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid4, uuid5
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from .config import settings
from .db import get_db
from .errors import ApiError
from .models import Event, Recommendation, recovery_cases as cases, reviewers, reviewer_profiles, handoffs, recovery_history
from .routers.ops import require_admin

router = APIRouter(prefix="/v1/recovery", tags=["shipment recovery"])


def now():
    return datetime.now(timezone.utc)


def record(db, rid, action, actor):
    db.execute(insert(recovery_history).values(entry_id=str(uuid4()), recommendation_id=rid,
        at=now(), action=action, actor=actor))


Role = Literal["logistics_planner","supervisor","manager","policy_owner"]


class ReviewerProfile(BaseModel):
    role: Role = "logistics_planner"
    available: bool = True


class ReviewerIn(ReviewerProfile):
    reviewer_id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.@-]+$")
    region: str = Field(min_length=1,max_length=120)


@router.post("/reviewers", dependencies=[Depends(require_admin)], status_code=201)
def enroll(body: ReviewerIn, db: Session = Depends(get_db)):
    token = secrets.token_urlsafe(32)
    db.execute(insert(reviewers).values(**body.model_dump(include={"reviewer_id","region"}),token_hash=hashlib.sha256(token.encode()).hexdigest()))
    db.execute(insert(reviewer_profiles).values(reviewer_id=body.reviewer_id,role=body.role,available=body.available))
    db.commit()
    return {"reviewer_id":body.reviewer_id,"token":token}


def eligible(rec, event, action=None):
    if action is None:
        action = next(iter(rec.payload.get("recommended_actions", [])), {})
    required = action.get("approver_role", "logistics_planner")
    return select(reviewers.c.reviewer_id).select_from(reviewers.outerjoin(reviewer_profiles)).where(
        reviewers.c.region.in_(["*", event.features.get("order_region")]),
        func.coalesce(reviewer_profiles.c.available, True),
        func.coalesce(reviewer_profiles.c.role,"logistics_planner") == required)


def select_reviewer(db, rec, event, exclude=None):
    workload = select(func.count()).select_from(cases).where(cases.c.reviewer_id == reviewers.c.reviewer_id,
        cases.c.state.in_(["pending","overdue"])).correlate(reviewers).scalar_subquery()
    query = eligible(rec,event)
    if exclude:
        query = query.where(reviewers.c.reviewer_id != exclude)
    return db.scalar(query.order_by(workload,reviewers.c.reviewer_id).limit(1))


def open_case(db, rec, event):
    assignee = select_reviewer(db,rec,event)
    db.execute(insert(cases).values(recommendation_id=rec.recommendation_id, reviewer_id=assignee,
        deadline=now()+timedelta(hours=settings.recovery_approval_hours),state="pending"))
    record(db, rec.recommendation_id, "assigned" if assignee else "awaiting_assignment", "risk-assessment")


def reviewer_identity(db, credential):
    digest = hashlib.sha256((credential or "").encode()).hexdigest()
    actor = db.scalar(select(reviewers.c.reviewer_id).select_from(reviewers.outerjoin(reviewer_profiles))
                      .where(reviewers.c.token_hash == digest, func.coalesce(reviewer_profiles.c.available, True)))
    if not actor:
        raise ApiError(401, "reviewer_required", "An active reviewer credential is required.")
    return actor


def decide(db, rec, body, credential, action_index=0):
    actor = reviewer_identity(db, credential)
    action = None
    if body.decision == "approved":
        actions = rec.payload.get("recommended_actions", [])
        if not 0 <= action_index < len(actions):
            raise ApiError(422, "invalid_strategy", "Choose an available recovery action.")
        action = actions[action_index]
    if not db.scalar(eligible(rec, db.get(Event,rec.event_id), action).where(reviewers.c.reviewer_id==actor)):
        raise ApiError(403,"reviewer_ineligible","This reviewer is unavailable or lacks the required approval role.")
    if rec.status != "pending_review":
        raise ApiError(409,"already_decided","This recommendation already has a decision.")
    rid = rec.recommendation_id
    case = db.execute(select(cases).where(cases.c.recommendation_id == rid)).mappings().first()
    if not case:
        open_case(db,rec,db.get(Event,rec.event_id))
    result = db.scalar(update(cases).where(cases.c.recommendation_id == rid, cases.c.reviewer_id == actor,
        cases.c.state.in_(["pending","overdue"])).values(state=body.decision).returning(cases.c.recommendation_id))
    if result is None:
        raise ApiError(409,"decision_unavailable","This review is unassigned, assigned elsewhere or already decided.")
    record(db,rid,body.decision,actor)
    if body.decision == "approved":
        db.execute(insert(handoffs).values(intervention_id=str(uuid4()),recommendation_id=rid,
            approved_action=json.dumps(action),state="queued"))
        record(db,rid,"sandbox_handoff_queued",actor)
    return actor


@router.get("/cases/{rid}")
def detail(rid: str, db: Session = Depends(get_db)):
    case = db.execute(select(cases).where(cases.c.recommendation_id == rid)).mappings().first()
    if not case:
        raise ApiError(404,"case_missing","Recovery case unavailable.")
    handoff = db.execute(select(handoffs.c.intervention_id,handoffs.c.state,handoffs.c.receipt,handoffs.c.outcome,handoffs.c.approved_action)
        .where(handoffs.c.recommendation_id == rid)).mappings().first()
    timeline = db.execute(select(recovery_history.c.at,recovery_history.c.action,recovery_history.c.actor)
        .where(recovery_history.c.recommendation_id == rid).order_by(recovery_history.c.at)).mappings().all()
    def utc(value):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return {**case,"deadline":utc(case["deadline"]),"handoff":{**handoff, "approved_action":json.loads(handoff["approved_action"])} if handoff else None,
            "timeline":[{**entry,"at":utc(entry["at"])} for entry in timeline],"fulfillment_environment":"sandbox"}


@router.post("/handoffs/{iid}/sandbox-ack", dependencies=[Depends(require_admin)])
def acknowledge(iid: str, db: Session = Depends(get_db)):
    receipt = "sandbox-"+iid
    rid = db.scalar(update(handoffs).where(handoffs.c.intervention_id == iid,handoffs.c.state.in_(["queued","reconcile"]))
        .values(state="acknowledged",receipt=receipt).returning(handoffs.c.recommendation_id))
    if rid:
        record(db,rid,"sandbox_acknowledged","sandbox-adapter")
        db.commit()
    elif not db.scalar(select(handoffs.c.receipt).where(handoffs.c.intervention_id==iid)):
        raise ApiError(404,"handoff_missing","Unknown intervention.")
    return {"intervention_id":iid,"receipt":receipt,"environment":"sandbox"}


class OutcomeIn(BaseModel):
    result: Literal["successful","partially_successful","unsuccessful"]
    evidence: str = Field(min_length=1,max_length=2000,pattern=r"\S")


@router.post("/handoffs/{iid}/sandbox-outcome", dependencies=[Depends(require_admin)])
def sandbox_outcome(iid: str, body: OutcomeIn, db: Session = Depends(get_db)):
    rid = db.scalar(update(handoffs).where(handoffs.c.intervention_id==iid,handoffs.c.state=="acknowledged")
        .values(state="closed",outcome=body.result,evidence=body.evidence).returning(handoffs.c.recommendation_id))
    if not rid:
        raise ApiError(409,"outcome_unavailable","An acknowledged, open intervention is required.")
    db.execute(update(cases).where(cases.c.recommendation_id==rid).values(state="closed"))
    record(db,rid,"simulated_outcome_"+body.result,"sandbox-adapter")
    rec = db.get(Recommendation, rid)
    if rec.payload.get("priority_rule") == "overdue-v1":
        from .models import tracking, notices
        order = db.execute(select(tracking).where(tracking.c.event_id == rec.event_id)).mappings().first()
        if order:
            mail_state = ("board only" if not order["email"] else
                          "preview" if settings.autorax_mode == "local" else "pending")
            db.execute(insert(notices).values(id=str(uuid4()), event_id=rec.event_id, at=now().isoformat(),
                stage=order["stage"], location=order["location"], due=order["due"], strategy=order["strategy"],
                message=f"Recovery simulation finished with result: {body.result.replace('_', ' ')}. "
                        "The last recorded checkpoint is unchanged.", state=mail_state))

    next_review = None
    if body.result == "unsuccessful":
        rec = db.get(Recommendation, rid)
        attempted = db.scalars(select(handoffs.c.approved_action).join(Recommendation,
            Recommendation.recommendation_id == handoffs.c.recommendation_id)
            .where(Recommendation.event_id == rec.event_id)).all()
        used = {json.loads(action).get("action") for action in attempted}
        alternatives = [a for a in rec.payload.get("recommended_actions", [])
                        if a.get("action") and a["action"] not in used]
        if alternatives and len(attempted) < settings.recovery_max_interventions:
            candidate = Recommendation(event_id=rec.event_id,prediction_id=rec.prediction_id,
                idempotency_key="fallback:"+iid,risk_summary=rec.risk_summary,evidence_status=rec.evidence_status,
                payload={**rec.payload,"recommended_actions": alternatives})
            db.add(candidate)
            db.flush()
            open_case(db,candidate,db.get(Event,rec.event_id))
            next_review = candidate.recommendation_id
            record(db,rid,"secondary_review_created","sandbox-adapter")
            record(db,next_review,"fallback_after_"+iid,"sandbox-adapter")
        else:
            record(db,rid,"recovery_options_exhausted","sandbox-adapter")
    db.commit()
    return {"outcome":body.result,"evidence_class":"simulated","next_recommendation_id":next_review}

@router.get("/sandbox-pending", dependencies=[Depends(require_admin)])
def pending_handoffs(db: Session = Depends(get_db)):
    return [{"intervention_id": iid} for iid in db.scalars(select(handoffs.c.intervention_id)
        .where(handoffs.c.state=="queued").order_by(handoffs.c.intervention_id).limit(100))]


@router.post("/sweep", dependencies=[Depends(require_admin)])
def sweep(db: Session = Depends(get_db)):
    """Audit each deadline crossing once, including across concurrent scheduler calls."""
    legacy = db.execute(select(Recommendation,Event).join(Event,Event.event_id==Recommendation.event_id)
        .outerjoin(cases,cases.c.recommendation_id==Recommendation.recommendation_id)
        .where(Event.data_class=="operational_input",Recommendation.status=="pending_review",
               cases.c.recommendation_id.is_(None))
        .order_by(Recommendation.created_at,Recommendation.recommendation_id).limit(100)).all()
    adopted = 0
    for rec,event in legacy:
        try:
            with db.begin_nested():
                open_case(db,rec,event)
                record(db,rec.recommendation_id,"existing_review_adopted","WF-11")
        except IntegrityError:
            if not db.scalar(select(cases.c.recommendation_id).where(cases.c.recommendation_id==rec.recommendation_id)):
                raise
        else:
            adopted += 1
    overdue = db.scalars(update(cases).where(cases.c.deadline <= now(),cases.c.state=="pending")
        .values(state="overdue").returning(cases.c.recommendation_id)).all()
    for rid in overdue:
        record(db,rid,"approval_overdue","WF-11")
        rec = db.get(Recommendation,rid)
        owner = db.scalar(select(cases.c.reviewer_id).where(cases.c.recommendation_id==rid))
        replacement = select_reviewer(db,rec,db.get(Event,rec.event_id),exclude=owner)
        if replacement:
            db.execute(update(cases).where(cases.c.recommendation_id==rid).values(reviewer_id=replacement))
            record(db,rid,"overdue_reassignment",replacement)
    waiting = db.scalars(select(cases.c.recommendation_id).where(cases.c.reviewer_id.is_(None),
        cases.c.state.in_(["pending","overdue"])).with_for_update()).all()
    for rid in waiting:
        rec = db.get(Recommendation,rid)
        replacement = select_reviewer(db,rec,db.get(Event,rec.event_id))
        if replacement:
            db.execute(update(cases).where(cases.c.recommendation_id==rid).values(reviewer_id=replacement))
            record(db,rid,"assigned_after_availability_change",replacement)
    due = db.execute(select(cases.c.recommendation_id,cases.c.reviewer_id).where(
        cases.c.state=="pending", cases.c.reviewer_id.is_not(None), cases.c.deadline>now(),
        cases.c.deadline<=now()+timedelta(minutes=settings.recovery_reminder_minutes)).with_for_update()).all()
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    insert_once = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    reminders = 0
    for rid, owner in due:
        entry_id = str(uuid5(NAMESPACE_URL,f"autorax:deadline:{rid}:{owner}"))
        inserted = db.scalar(insert_once(recovery_history).values(entry_id=entry_id,recommendation_id=rid,
            at=now(),action="approval_due_soon",actor="WF-11").on_conflict_do_nothing(
            index_elements=["entry_id"]).returning(recovery_history.c.entry_id))
        reminders += int(inserted is not None)
    db.commit()
    return {"escalated":len(overdue),"in_app_reminders":reminders,"adopted":adopted}


class AssignmentIn(BaseModel):
    reviewer_id: str = Field(min_length=1,max_length=120)


@router.post("/cases/{rid}/assign", dependencies=[Depends(require_admin)])
def assign(rid: str, body: AssignmentIn, db: Session = Depends(get_db)):
    rec = db.get(Recommendation,rid)
    event = db.scalar(select(Event).join(Recommendation,Recommendation.event_id==Event.event_id)
        .where(Recommendation.recommendation_id==rid))
    if not event or not db.scalar(eligible(rec,event).where(reviewers.c.reviewer_id==body.reviewer_id)):
        raise ApiError(422,"ineligible_assignment","Reviewer or region is ineligible.")
    changed = db.scalar(update(cases).where(cases.c.recommendation_id==rid,
        cases.c.state.in_(["pending","overdue"])).values(reviewer_id=body.reviewer_id).returning(cases.c.recommendation_id))
    if changed is None:
        raise ApiError(409,"assignment_unavailable","Case is missing or decided.")
    record(db,rid,"assigned_by_administrator",body.reviewer_id)
    db.commit()
    return {"reviewer_id":body.reviewer_id}

@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    counts = dict(db.execute(select(cases.c.state,func.count()).group_by(cases.c.state)).all())
    queued = db.scalar(select(func.count()).select_from(handoffs).where(handoffs.c.state=="queued"))
    overdue = db.scalar(select(func.count()).select_from(cases).where(
        cases.c.state.in_(["pending","overdue"]),cases.c.deadline <= now()))
    simulated = dict(db.execute(select(handoffs.c.outcome,func.count())
        .where(handoffs.c.state=="closed").group_by(handoffs.c.outcome)).all())
    dispatch = dict(db.execute(select(handoffs.c.state, func.count()).group_by(handoffs.c.state)).all())
    return {"dispatch": {key: dispatch.get(key, 0) for key in ("retry_wait", "reconcile", "dead_letter")},
            "awaiting_decision":counts.get("pending",0)+counts.get("overdue",0),
            "overdue":overdue,"awaiting_sandbox_receipt":queued,"simulated_outcomes":simulated}

@router.put("/reviewers/{reviewer_id}/profile",dependencies=[Depends(require_admin)])
def update_profile(reviewer_id: str, body: ReviewerProfile, db: Session = Depends(get_db)):
    if not db.scalar(select(reviewers.c.reviewer_id).where(reviewers.c.reviewer_id==reviewer_id).with_for_update()):
        raise ApiError(404,"reviewer_missing","Reviewer not found.")
    changed = db.scalar(update(reviewer_profiles).where(reviewer_profiles.c.reviewer_id==reviewer_id)
        .values(**body.model_dump()).returning(reviewer_profiles.c.reviewer_id))
    if not changed:
        db.execute(insert(reviewer_profiles).values(reviewer_id=reviewer_id,**body.model_dump()))
    rows = db.scalars(select(cases.c.recommendation_id).where(cases.c.reviewer_id==reviewer_id,
        cases.c.state.in_(["pending","overdue"])).with_for_update()).all()
    moved = 0
    for rid in rows:
        rec = db.get(Recommendation,rid)
        event = db.get(Event,rec.event_id)
        if db.scalar(eligible(rec,event).where(reviewers.c.reviewer_id==reviewer_id)):
            continue
        replacement = select_reviewer(db,rec,event)
        db.execute(update(cases).where(cases.c.recommendation_id==rid).values(reviewer_id=replacement))
        record(db,rid,"eligibility_changed_reassigned" if replacement else "awaiting_assignment",replacement or "administrator")
        moved += 1
    db.commit()
    return {"reviewer_id":reviewer_id,"reassigned":moved,**body.model_dump()}

@router.get("/administration",dependencies=[Depends(require_admin)])
def administration(db: Session = Depends(get_db)):
    workload = select(func.count()).select_from(cases).where(cases.c.reviewer_id==reviewers.c.reviewer_id,
        cases.c.state.in_(["pending","overdue"])).correlate(reviewers).scalar_subquery()
    rows = db.execute(select(reviewers.c.reviewer_id,reviewers.c.region,
        func.coalesce(reviewer_profiles.c.role,"logistics_planner").label("role"),
        func.coalesce(reviewer_profiles.c.available,True).label("available"),workload.label("pending"))
        .select_from(reviewers.outerjoin(reviewer_profiles)).order_by(reviewers.c.reviewer_id)).mappings().all()
    return {"reviewers":rows,"approval_hours":settings.recovery_approval_hours,
            "reminder_minutes":settings.recovery_reminder_minutes,"intervention_limit":settings.recovery_max_interventions}

@router.get("/shipments/{event_id}/timeline")
def shipment_timeline(event_id: str, db: Session=Depends(get_db)):
    from .models import Prediction, Outcome, WorkflowExecution
    event=db.get(Event,event_id)
    if event is None:
        raise ApiError(404,"event_missing","Shipment not found.")
    entries=[]
    def add(at,action,actor,reference):
        if at:
            entries.append({"at":at if at.tzinfo else at.replace(tzinfo=timezone.utc),
                            "action":action,"actor":actor,"reference":reference})
    add(event.ingested_at,"Shipment validated and recorded","shipment intake",event.source_record_id)
    for prediction in db.scalars(select(Prediction).where(Prediction.event_id==event_id)):
        add(prediction.created_at,"Shipment risk scored",prediction.model_version,prediction.prediction_id)
    for rec in db.scalars(select(Recommendation).where(Recommendation.event_id==event_id)):
        add(rec.created_at,"Recommendation recorded",rec.payload.get("generated_by","recommendation service"),rec.recommendation_id)
    for entry in db.execute(select(recovery_history).join(Recommendation,
        Recommendation.recommendation_id==recovery_history.c.recommendation_id)
        .where(Recommendation.event_id==event_id)).mappings():
        add(entry["at"],entry["action"].replace("_"," "),entry["actor"],entry["recommendation_id"])
    for run in db.scalars(select(WorkflowExecution).where(WorkflowExecution.event_id==event_id)):
        add(run.finished_at or run.started_at,"Workflow "+run.status,run.workflow,run.execution_id)
    for outcome in db.scalars(select(Outcome).where(Outcome.event_id==event_id)):
        add(outcome.closed_at,outcome.outcome.replace("_"," "),outcome.source+" delivery outcome",outcome.outcome_id)
    return {"event_id":event_id,"entries":sorted(entries,key=lambda item:item["at"])}
