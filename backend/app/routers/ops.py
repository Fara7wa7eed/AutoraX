"""Replay simulator, workflow execution log, and idempotent alerts (used by n8n WF-1/WF-2)."""
import hmac
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, Query, Request, Response
import httpx
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import replay
from ..config import settings
from ..db import get_db
from ..errors import ApiError
from ..models import (Alert, DisruptionRecommendation, Event, Prediction, ScenarioRun, StrategySelection,
                      WorkflowExecution, Recommendation)
from ..predictor import get_predictor
from ..schemas import (AlertDeliveryIn, AlertIn, AlertQueueItem, AlertResult, CursorState, ReplayBatch,
                       ReplayCommit, TelegramConfirmIn, TelegramFailureIn, TelegramQueueIn,
                       WorkflowExecutionIn, WorkflowExecutionOut)

router = APIRouter(prefix="/v1", tags=["replay & workflow"])
ORDER_WORKFLOW = "WF-17 Persistent CSV order processing"

CursorName = Query("default", min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")

TELEGRAM_LEASE = timedelta(minutes=2)
TELEGRAM_MAX_RETRY = timedelta(hours=6)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _latest_review(db: Session, event_id: str, *, lock: bool = False):
    query = (select(Recommendation).where(Recommendation.event_id == event_id)
             .order_by(Recommendation.created_at.desc(), Recommendation.recommendation_id.desc()).limit(1))
    return db.scalar(query.with_for_update() if lock else query)


def _latest_prediction(db: Session, event_id: str):
    return db.scalar(select(Prediction).where(Prediction.event_id == event_id)
                     .order_by(Prediction.created_at.desc(), Prediction.prediction_id.desc()).limit(1))


def _is_unreviewed_high(event: Event, prediction: Prediction | None, recommendation: Recommendation | None,
                        predictor=None) -> bool:
    if prediction is None or (predictor or get_predictor()).tier(prediction.risk_score, event.features.get("shipping_mode", "")) != "HIGH":
        return False
    if recommendation is not None:
        return recommendation.status == "pending_review"
    return event.status in {"predicted", "quarantined", "analyzed"}


def _insert_telegram_alert(db: Session, event: Event, reminder_number: int, now: datetime) -> tuple[Alert, bool]:
    key = (f"telegram:{event.event_id}:initial" if reminder_number == 0
           else f"telegram:{event.event_id}:reminder:{reminder_number}")
    existing = db.scalar(select(Alert).where(Alert.idempotency_key == key))
    if existing is not None:
        return existing, True
    row = Alert(event_id=event.event_id, channel="telegram", idempotency_key=key, status="pending",
                sent_at=now, created_at=now, next_attempt_at=now, reminder_number=reminder_number)
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
        return row, False
    except IntegrityError:
        existing = db.scalar(select(Alert).where(Alert.idempotency_key == key))
        if existing is None:
            raise
        return existing, True


def _queue_initial_telegram(db: Session, event: Event, now: datetime | None = None) -> tuple[Alert | None, bool]:
    if settings.autorax_mode == "pilot":
        return None, False
    now = now or datetime.now(timezone.utc)
    prediction = _latest_prediction(db, event.event_id)
    recommendation = _latest_review(db, event.event_id)
    if not _is_unreviewed_high(event, prediction, recommendation):
        return None, False
    return _insert_telegram_alert(db, event, 0, now)


def _telegram_message(db: Session, event: Event, prediction: Prediction, recommendation: Recommendation | None) -> str:
    features = event.features or {}
    order_id = event.source_record_id.strip() or event.event_id
    order_name = str(features.get("product_name") or features.get("order_name") or f"Order {order_id}")
    destination = ", ".join(str(v) for v in (features.get("order_region"), features.get("order_country")) if v)
    days = features.get("scheduled_shipping_days")
    due_date = None
    if isinstance(days, (int, float)) and not isinstance(days, bool) and days >= 0:
        anchor = _utc(event.event_time) or _utc(event.ingested_at)
        if anchor:
            due_date = (anchor + timedelta(days=int(days))).strftime("%b %d, %Y")
    data_note = {"operational_input": "Operational order", "real_historical_benchmark": "Historical replay record",
                 "synthetic_test": "Synthetic test record"}.get(event.data_class, "Order record")
    summary = recommendation.risk_summary.strip() if recommendation and recommendation.risk_summary else "AutoraX flagged this order as high risk for late delivery."
    summary = re.sub(r"(?:benchmark[- ]model )?risk score(?: of| is|:)?\s*\d+(?:\.\d+)?", "delivery risk", summary, flags=re.I)
    payload = recommendation.payload if recommendation else {}
    actions = payload.get("recommended_actions", []) if isinstance(payload, dict) else []
    if actions and isinstance(actions[0], dict):
        action = actions[0]
        labels = {"PRIORITISE": "Prioritise this order", "UPGRADE_MODE": "Use a faster shipping method",
                  "RESOURCE_SPLIT": "Split available resources", "CUSTOMER_NOTICE": "Contact the customer",
                  "REMEDY_OFFER": "Offer a remedy", "NO_ACTION": "No additional action"}
        strategy = labels.get(str(action.get("action", "")), "Review the recommended recovery action")
        if action.get("rationale"):
            rationale = re.sub(r"\b(?:LD|SOP)-\d+\b", "delivery guidance", str(action["rationale"]), flags=re.I)
            strategy += f" — {rationale}"
    else:
        strategy = "Review required information before choosing a recovery strategy."
    base = settings.public_web_url.rstrip("/")
    review_url = f"{base}/events/{quote(event.event_id, safe='')}"
    lines = [f"HIGH delivery risk — {data_note}", f"Order name/reference: {order_name}", f"Order ID: {order_id}"]
    if features.get("category_name"):
        lines.append(f"Item category: {features['category_name']}")
    if destination:
        lines.append(f"Destination: {destination}")
    if due_date:
        lines.append(f"Expected delivery date: {due_date}" + (" (schedule estimate)" if event.data_class != "operational_input" else ""))
    lines.extend([f"Risk level: HIGH", f"Why flagged: {summary}", f"Recommended recovery strategy: {strategy}",
                  f"Review status: {'Awaiting human review' if recommendation else 'Needs order-information review'}",
                  f"Review this order: {review_url}"])
    return "\n".join(lines)


def require_admin(x_admin_token: str = Header(""), request: Request = None):
    if (settings.autorax_mode == "competition_demo" and request is not None
            and getattr(request.state, "demo_operator", False)):
        return
    if not settings.admin_token or settings.admin_token == "change-me" or not hmac.compare_digest(x_admin_token.encode(), settings.admin_token.encode()):
        raise ApiError(401, "unauthorized", "admin token required")


def require_batch_operator(x_operator_token: str = Header(""), x_admin_token: str = Header("")):
    if settings.batch_operator_token and hmac.compare_digest(x_operator_token.encode(), settings.batch_operator_token.encode()):
        return
    require_admin(x_admin_token)


def _state(cur, ds) -> CursorState:
    return CursorState(name=cur.name, dataset_fingerprint=cur.dataset_fingerprint, position=cur.position,
                       total_rows=len(ds), pending_batch_token=cur.pending_batch_token)


@router.get("/sim/next-batch", dependencies=[Depends(require_batch_operator)], response_model=ReplayBatch)
def next_batch(cursor: str = CursorName, size: int | None = Query(None, ge=1), db: Session = Depends(get_db)):
    size = min(size or settings.replay_default_batch_size, settings.replay_max_batch_size)
    ds, cur, token, events = replay.next_batch(db, cursor, size)
    return ReplayBatch(batch_token=token, dataset_fingerprint=ds.fingerprint, position=cur.position,
                       total_rows=len(ds), events=events, exhausted=token is None)


@router.post("/sim/commit", dependencies=[Depends(require_batch_operator)], response_model=CursorState)
def commit_batch(body: ReplayCommit, cursor: str = CursorName, db: Session = Depends(get_db)):
    cur = replay.commit_batch(db, cursor, body.batch_token)
    return _state(cur, replay.load_dataset())


@router.get("/sim/cursor", response_model=CursorState)
def cursor_state(cursor: str = CursorName, db: Session = Depends(get_db)):
    ds = replay.load_dataset()
    cur = replay._cursor(db, cursor, ds)
    db.commit()
    return _state(cur, ds)


@router.get("/order-processing/status")
def order_processing_status(db: Session = Depends(get_db)) -> dict:
    """Summary of the persistent CSV cursor and its actual n8n execution records."""
    if settings.autorax_mode == "competition_demo":
        return {"total_available": 0, "processed": 0, "remaining": 0, "failed": 0,
                "current_execution": None, "last_processing_at": None,
                "last_batch": {"processed": 0, "tiers": {"LOW": 0, "MEDIUM": 0, "HIGH": 0}, "event_ids": []},
                "execution_disclosure": "External workflow execution is disabled in the competition demo."}
    ds = replay.load_dataset()
    cur = replay._cursor(db, "incoming_orders", ds)
    db.commit()
    latest = db.scalar(select(WorkflowExecution).where(WorkflowExecution.workflow == ORDER_WORKFLOW)
                       .order_by(WorkflowExecution.started_at.desc()).limit(1))
    last_batch_run = db.scalar(select(WorkflowExecution).where(
        WorkflowExecution.workflow == ORDER_WORKFLOW, WorkflowExecution.status == "succeeded",
        WorkflowExecution.stage.like("batch_processed_%"))
        .order_by(WorkflowExecution.started_at.desc()).limit(1))
    failed = db.scalar(select(func.count()).select_from(Event).where(
        Event.source_dataset == settings.replay_source_dataset,
        Event.data_class == settings.replay_data_class, Event.status == "failed")) or 0

    last_batch = {"processed": 0, "tiers": {"LOW": 0, "MEDIUM": 0, "HIGH": 0}, "event_ids": []}
    match = re.fullmatch(r"batch_processed_(\d+)", last_batch_run.stage or "") if last_batch_run else None
    batch_size = int(match.group(1)) if match else 0
    if batch_size and cur.position:
        start = max(0, cur.position - batch_size)
        event_ids = [replay.replay_event(db, ds, i)[0].event_id for i in range(start, cur.position)]
        predictor = get_predictor()
        pred_query = (select(Prediction, Event).join(Event, Event.event_id == Prediction.event_id)
                      .where(Prediction.event_id.in_(event_ids)))
        if model_version := getattr(predictor, "meta", {}).get("model_version"):
            pred_query = pred_query.where(Prediction.model_version == model_version)
        rows = db.execute(pred_query).all()
        for prediction, event in rows:
            tier = predictor.tier(prediction.risk_score, event.features.get("shipping_mode", ""))
            last_batch["tiers"][tier] += 1
            last_batch["event_ids"].append(event.event_id)
        last_batch["processed"] = len(rows)

    return {
        "total_available": len(ds), "processed": cur.position,
        "remaining": max(0, len(ds) - cur.position), "failed": failed,
        "current_execution": ({"status": latest.status, "stage": latest.stage, "error_code": latest.error_code,
                               "started_at": _utc(latest.started_at), "finished_at": _utc(latest.finished_at)}
                              if latest else None),
        "last_processing_at": last_batch_run.finished_at if last_batch_run else None,
        "last_batch": last_batch,
        "execution_disclosure": "CSV source processing and saved predictions only; no shipment changes are executed.",
    }


@router.post("/order-processing/process-next", dependencies=[Depends(require_batch_operator)])
def process_next_orders(batch_size: int = Query(10, ge=1, le=500), db: Session = Depends(get_db)) -> dict:
    """Trigger WF-17 through its configured webhook; never run the CSV pipeline directly here."""
    if not settings.n8n_order_processing_webhook_url:
        raise ApiError(503, "n8n_not_configured", "Order processing is unavailable because the WF-17 webhook is not configured")
    running = db.scalar(select(WorkflowExecution).where(
        WorkflowExecution.workflow == ORDER_WORKFLOW, WorkflowExecution.status == "running",
        WorkflowExecution.started_at >= datetime.now(timezone.utc) - timedelta(minutes=5))
        .order_by(WorkflowExecution.started_at.desc()).limit(1))
    if running:
        raise ApiError(409, "order_processing_running", "An order batch is already processing", {"execution_id": running.execution_id})
    request_options = {}
    if settings.n8n_webhook_token:
        request_options["headers"] = {"X-AutoraX-Webhook-Token": settings.n8n_webhook_token}
    elif settings.n8n_order_processing_token_file:
        try:
            token = Path(settings.n8n_order_processing_token_file).read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError) as exc:
            raise ApiError(503, "n8n_credential_unavailable", "The CSV workflow credential could not be read.") from exc
        if not token:
            raise ApiError(503, "n8n_credential_unavailable", "The CSV workflow credential is empty.")
        request_options["headers"] = {"X-Admin-Token": token}
    from ..automation_budget import reserve
    if not reserve(2):
        raise ApiError(503, "trial_budget_unavailable", "Trial dispatch paused. CSV progress is saved.")
    try:
        response = httpx.post(settings.n8n_order_processing_webhook_url,
                              json={"batch_size": batch_size}, timeout=20, **request_options)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise ApiError(502, "n8n_unavailable", "Could not start the WF-17 order workflow") from exc
    try:
        result = response.json()
    except ValueError:
        result = {"message": response.text[:500]}
    return {"accepted": True, "batch_size": batch_size, "workflow": ORDER_WORKFLOW, "result": result,
            "execution_disclosure": "The workflow records processing results; it does not execute shipment changes."}


@router.get("/automation/trial-budget")
def trial_budget(db: Session = Depends(get_db)) -> dict:
    from ..automation_budget import report
    return report(db)


from ..automation_budget import TrialSnapshot


@router.put("/automation/trial-budget", dependencies=[Depends(require_admin)])
def reconcile_trial_budget(body: TrialSnapshot, db: Session = Depends(get_db)) -> dict:
    from ..automation_budget import reconcile
    return reconcile(db, body)


@router.post("/sim/reset", response_model=CursorState, dependencies=[Depends(require_admin)])
def reset(cursor: str = CursorName, db: Session = Depends(get_db)):
    cur = replay.reset_cursor(db, cursor)
    return _state(cur, replay.load_dataset())


@router.put("/workflows/{execution_id}", response_model=WorkflowExecutionOut)
def upsert_execution(execution_id: str, body: WorkflowExecutionIn, db: Session = Depends(get_db)):
    if body.execution_id != execution_id:
        raise ApiError(422, "execution_id_mismatch", "body execution_id differs from path")
    if body.event_id and db.get(Event, body.event_id) is None:
        raise ApiError(422, "event_not_found", "event_id does not exist", {"event_id": body.event_id})
    row = db.get(WorkflowExecution, execution_id)
    if row is None:
        row = WorkflowExecution(**body.model_dump())
        db.add(row)
    else:
        for k, v in body.model_dump(exclude_unset=True).items():
            setattr(row, k, v)
    db.commit()
    return row


@router.get("/workflows/{execution_id}", response_model=WorkflowExecutionOut)
def get_execution(execution_id: str, db: Session = Depends(get_db)):
    row = db.get(WorkflowExecution, execution_id)
    if row is None:
        raise ApiError(404, "execution_not_found", "workflow execution not found")
    return row


@router.get("/workflows", response_model=list[WorkflowExecutionOut])
def list_executions(event_id: str | None = None, limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    q = select(WorkflowExecution)
    if event_id:
        q = q.where(WorkflowExecution.event_id == event_id)
    return db.scalars(q.order_by(WorkflowExecution.started_at.desc()).limit(limit)).all()


@router.post("/alerts", response_model=AlertResult, status_code=201)
def create_alert(body: AlertIn, response: Response, db: Session = Depends(get_db)):
    """Queue an idempotent notification; delivery is acknowledged only after the channel confirms it."""
    existing = db.scalar(select(Alert).where(Alert.idempotency_key == body.idempotency_key))
    if existing is None:
        if db.get(Event, body.event_id) is None:
            raise ApiError(422, "event_not_found", "event_id does not exist", {"event_id": body.event_id})
        existing = Alert(**body.model_dump(), status="pending")
        db.add(existing)
        try:
            db.commit()
            return AlertResult(alert_id=existing.alert_id, duplicate=False)
        except IntegrityError:  # concurrent duplicate
            db.rollback()
            existing = db.scalar(select(Alert).where(Alert.idempotency_key == body.idempotency_key))
    response.status_code = 200
    return AlertResult(alert_id=existing.alert_id, duplicate=True)


@router.get("/alerts/pending", dependencies=[Depends(require_admin)])
def pending_alerts(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    rows = db.execute(select(Alert, Event).join(Event, Event.event_id == Alert.event_id)
                      .where(Alert.channel == "telegram", Alert.status == "pending")
                      .order_by(Alert.sent_at, Alert.alert_id).limit(limit)).all()
    return {"items": [AlertQueueItem(alert_id=a.alert_id, event_id=e.event_id, source_record_id=e.source_record_id,
                                      data_class=e.data_class, status="pending").model_dump() for a, e in rows]}


@router.post("/alerts/telegram/queue", dependencies=[Depends(require_admin)])
def queue_telegram_alert(body: TelegramQueueIn, db: Session = Depends(get_db)) -> dict:
    event = db.get(Event, body.event_id)
    if event is None:
        raise ApiError(404, "event_not_found", "event not found")
    alert, duplicate = _queue_initial_telegram(db, event)
    db.commit()
    return {"eligible": alert is not None, "alert_id": alert.alert_id if alert else None, "duplicate": duplicate}


@router.post("/alerts/telegram/sweep", dependencies=[Depends(require_admin)])
def sweep_telegram_alerts(db: Session = Depends(get_db)) -> dict:
    """Queue initial high-risk notices and due reminders. No daily cap; decisions are rechecked at claim time."""
    now = datetime.now(timezone.utc)
    created = 0
    eligible_events = 0
    predictor = get_predictor()
    interval = timedelta(hours=max(1, settings.telegram_reminder_interval_hours))
    latest_prediction_id = (select(Prediction.prediction_id).where(Prediction.event_id == Event.event_id)
        .order_by(Prediction.created_at.desc(), Prediction.prediction_id.desc()).limit(1).correlate(Event).scalar_subquery())
    latest_recommendation_id = (select(Recommendation.recommendation_id).where(Recommendation.event_id == Event.event_id)
        .order_by(Recommendation.created_at.desc(), Recommendation.recommendation_id.desc()).limit(1).correlate(Event).scalar_subquery())
    latest_alert_id = (select(Alert.alert_id).where(Alert.event_id == Event.event_id, Alert.channel == "telegram")
        .order_by(Alert.created_at.desc(), Alert.alert_id.desc()).limit(1).correlate(Event).scalar_subquery())
    high_conditions = []
    thresholds = getattr(predictor, "thresholds", None)
    if thresholds:
        mode = Event.features["shipping_mode"].as_string()
        known_modes = [name for name in thresholds if name != "default"]
        high_conditions = [and_(mode == name, Prediction.risk_score >= value["high"])
                           for name, value in thresholds.items() if name != "default"]
        default = thresholds.get("default")
        if default:
            high_conditions.append(and_(or_(mode.is_(None), mode.not_in(known_modes)),
                                        Prediction.risk_score >= default["high"]) if known_modes
                                  else Prediction.risk_score >= default["high"])
    statement = (select(Event, Prediction, Recommendation, Alert)
        .join(Prediction, Prediction.prediction_id == latest_prediction_id)
        .outerjoin(Recommendation, Recommendation.recommendation_id == latest_recommendation_id)
        .outerjoin(Alert, Alert.alert_id == latest_alert_id)
        .where(or_(Recommendation.recommendation_id.is_(None), Recommendation.status == "pending_review")))
    if high_conditions:
        statement = statement.where(or_(*high_conditions))
    candidates = db.execute(statement).all()
    for event, prediction, recommendation, latest in candidates:
        if not _is_unreviewed_high(event, prediction, recommendation, predictor):
            continue
        eligible_events += 1
        if latest is None:
            alert, duplicate = _insert_telegram_alert(db, event, 0, now)
        elif latest.status in {"pending", "sending"}:
            continue
        elif latest.status == "delivered" and _utc(latest.sent_at) and now >= _utc(latest.sent_at) + interval:
            alert, duplicate = _insert_telegram_alert(db, event, latest.reminder_number + 1, now)
        elif latest.status == "cancelled":
            alert, duplicate = _insert_telegram_alert(db, event, latest.reminder_number + 1, now)
        else:
            continue
        if not duplicate:
            created += 1
    from ..operational_priority import pending_high
    for event, _ in pending_high(db, now):
        alert, duplicate = _insert_telegram_alert(db, event, 0, now)
        created += int(not duplicate)
    db.commit()
    return {"eligible_orders": eligible_events, "alerts_created": created, "alerts_waiting": db.scalar(
        select(func.count()).select_from(Alert).where(Alert.channel == "telegram", Alert.status.in_(("pending", "sending")))) or 0}


@router.get("/alerts/telegram/due", dependencies=[Depends(require_admin)])
def due_telegram_alerts(limit: int = Query(500, ge=1, le=500), offset: int = Query(0, ge=0),
                        db: Session = Depends(get_db)) -> dict:
    now = datetime.now(timezone.utc)
    due = or_(Alert.status == "pending", (Alert.status == "sending") & (Alert.lease_expires_at <= now))
    eligible_time = or_(Alert.next_attempt_at.is_(None), Alert.next_attempt_at <= now)
    rows = db.scalars(select(Alert).where(Alert.channel == "telegram", due, eligible_time)
                      .order_by(Alert.created_at, Alert.alert_id).offset(offset).limit(limit + 1)).all()
    return {"items": [{"alert_id": alert.alert_id} for alert in rows[:limit]],
            "has_more": len(rows) > limit, "next_offset": offset + limit if len(rows) > limit else None}


@router.post("/alerts/{alert_id}/telegram/claim", dependencies=[Depends(require_admin)])
def claim_telegram_alert(alert_id: str, db: Session = Depends(get_db)) -> dict:
    alert = db.scalar(select(Alert).where(Alert.alert_id == alert_id).with_for_update())
    if alert is None or alert.channel != "telegram":
        raise ApiError(404, "alert_not_found", "Telegram alert not found")
    now = datetime.now(timezone.utc)
    if alert.status in {"delivered", "cancelled"}:
        return {"eligible": False, "reason": alert.status}
    if alert.status == "sending" and _utc(alert.lease_expires_at) and _utc(alert.lease_expires_at) > now:
        return {"eligible": False, "reason": "already_claimed"}
    if _utc(alert.next_attempt_at) and _utc(alert.next_attempt_at) > now:
        return {"eligible": False, "reason": "retry_scheduled"}
    event = db.get(Event, alert.event_id)
    prediction = _latest_prediction(db, alert.event_id) if event else None
    recommendation = _latest_review(db, alert.event_id, lock=True) if event else None
    from ..operational_priority import classify
    from ..models import tracking
    operational = db.scalar(select(Recommendation).where(
        Recommendation.idempotency_key == "operational-overdue:" + alert.event_id))
    current = db.execute(select(tracking).where(tracking.c.event_id == alert.event_id)).mappings().first()
    operational_high = operational and operational.status == "pending_review" and classify(current, now)[0] == "HIGH"
    if operational_high:
        recommendation = operational
    if event is None or (not operational_high and not _is_unreviewed_high(event, prediction, recommendation, get_predictor())):
        alert.status = "cancelled"
        alert.claim_token = None
        alert.lease_expires_at = None
        db.commit()
        return {"eligible": False, "reason": "order_review_completed"}
    token = str(uuid.uuid4())
    alert.status = "sending"
    alert.claim_token = token
    alert.lease_expires_at = now + TELEGRAM_LEASE
    alert.attempt_count += 1
    alert.last_attempt_at = now
    alert.last_error = None
    db.commit()
    return {"eligible": True, "alert_id": alert.alert_id, "claim_token": token,
            "text": (f"Overdue order · {event.source_record_id}\n{operational.risk_summary}\n"
                     f"Open AutoraX to review the proposed action: {settings.public_web_url.rstrip('/')}/actions"
                     if operational_high else _telegram_message(db, event, prediction, recommendation))}


@router.post("/alerts/{alert_id}/telegram/confirmed", dependencies=[Depends(require_admin)])
def confirm_telegram_alert(alert_id: str, body: TelegramConfirmIn, db: Session = Depends(get_db)) -> dict:
    alert = db.get(Alert, alert_id)
    if alert is None or alert.channel != "telegram":
        raise ApiError(404, "alert_not_found", "Telegram alert not found")
    if alert.status != "sending" or not hmac.compare_digest(alert.claim_token or "", body.claim_token):
        raise ApiError(409, "claim_expired", "Telegram delivery claim is no longer current")
    alert.status = "delivered"
    alert.sent_at = datetime.now(timezone.utc)
    alert.next_attempt_at = None
    alert.lease_expires_at = None
    alert.claim_token = None
    alert.provider_message_id = body.provider_message_id
    db.commit()
    return {"status": "delivered", "provider_message_id": alert.provider_message_id}


@router.post("/alerts/{alert_id}/telegram/failed", dependencies=[Depends(require_admin)])
def fail_telegram_alert(alert_id: str, body: TelegramFailureIn, db: Session = Depends(get_db)) -> dict:
    alert = db.get(Alert, alert_id)
    if alert is None or alert.channel != "telegram":
        raise ApiError(404, "alert_not_found", "Telegram alert not found")
    if alert.status != "sending" or not hmac.compare_digest(alert.claim_token or "", body.claim_token):
        raise ApiError(409, "claim_expired", "Telegram delivery claim is no longer current")
    backoff = min(30 * (2 ** min(max(0, alert.attempt_count - 1), 10)), int(TELEGRAM_MAX_RETRY.total_seconds()))
    delay = max(backoff, body.retry_after_seconds or 0)
    alert.status = "pending"
    alert.next_attempt_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
    alert.lease_expires_at = None
    alert.claim_token = None
    alert.last_error = body.error[:1000]
    db.commit()
    return {"status": "queued_for_retry", "retry_after_seconds": delay}


@router.post("/alerts/delivered", dependencies=[Depends(require_admin)])
def mark_alerts_delivered(body: AlertDeliveryIn, db: Session = Depends(get_db)):
    rows = db.scalars(select(Alert).where(Alert.alert_id.in_(body.alert_ids), Alert.channel == "telegram",
                                          Alert.status == "sending")).all()
    confirmed = []
    for row in rows:
        claim = body.claim_tokens.get(row.alert_id, "")
        message_id = body.provider_message_ids.get(row.alert_id, "")
        if not claim or not message_id or not hmac.compare_digest(row.claim_token or "", claim):
            continue
        row.status = "delivered"
        row.sent_at = datetime.now(timezone.utc)
        row.provider_message_id = message_id
        row.claim_token = None
        row.lease_expires_at = None
        row.next_attempt_at = None
        confirmed.append(row.alert_id)
    db.commit()
    return {"delivered": len(confirmed), "alert_ids": confirmed}


@router.get("/automation/impact")
def automation_impact(days: int = Query(30, ge=1, le=365), shipment_status: str | None = None,
                      db: Session = Depends(get_db)) -> dict:
    """Read-only automation KPIs from persisted events, provider acknowledgements and workflow outcomes."""
    allowed_statuses = {"pending", "predicted", "analyzed", "failed", "quarantined"}
    if shipment_status and shipment_status not in allowed_statuses:
        raise ApiError(422, "invalid_shipment_status", "unsupported shipment status",
                       {"allowed": sorted(allowed_statuses)})
    since = datetime.now(timezone.utc) - timedelta(days=days)
    event_filters = [Event.ingested_at >= since]
    if shipment_status:
        event_filters.append(Event.status == shipment_status)
    classes = ("real_historical_benchmark", "synthetic_test", "operational_input")
    shipment_metrics = {key: {"records": 0, "processed": 0, "risks_detected": 0} for key in classes}
    for data_class, count in db.execute(select(Event.data_class, func.count()).where(*event_filters)
                                        .group_by(Event.data_class)).all():
        shipment_metrics.setdefault(data_class, {"records": 0, "processed": 0, "risks_detected": 0})
        shipment_metrics[data_class]["records"] = count

    predictor = get_predictor()
    predictions = db.execute(select(Prediction.risk_score, Event.features, Event.data_class)
        .join(Event, Event.event_id == Prediction.event_id)
        .where(Prediction.model_version == predictor.meta["model_version"], *event_filters)).all()
    for risk_score, features, data_class in predictions:
        if data_class not in shipment_metrics:
            shipment_metrics[data_class] = {"records": 0, "processed": 0, "risks_detected": 0}
        bucket = shipment_metrics[data_class]
        bucket["processed"] += 1
        if predictor.tier(risk_score, (features or {}).get("shipping_mode", "")) != "LOW":
            bucket["risks_detected"] += 1

    delivered_rows = db.execute(select(Event.data_class, func.count()).select_from(Alert).join(
        Event, Event.event_id == Alert.event_id).where(Alert.status == "delivered", Alert.channel == "telegram",
        Alert.sent_at >= since, *event_filters).group_by(Event.data_class)).all()
    telegram_by_class = {key: 0 for key in classes}
    telegram_by_class.update({key: count for key, count in delivered_rows})

    executions = db.scalars(select(WorkflowExecution).where(WorkflowExecution.started_at >= since)
                            .order_by(WorkflowExecution.started_at.desc())).all()
    execution_counts: dict[str, dict[str, int]] = {}
    for row in executions:
        counts = execution_counts.setdefault(row.workflow, {"recorded": 0, "succeeded": 0, "failed": 0,
                                                            "running": 0, "retrying": 0})
        counts["recorded"] += 1
        if row.status in counts:
            counts[row.status] += 1

    def workflow_summary(name: str) -> dict:
        rows = [row for row in executions if row.workflow == name]
        last = rows[0] if rows else None
        latest_success = next((row for row in rows if row.status == "succeeded"), None)
        return {**execution_counts.get(name, {"recorded": 0, "succeeded": 0, "failed": 0,
                                               "running": 0, "retrying": 0}),
                "last_status": last.status if last else None,
                "last_run_at": last.started_at if last else None,
                "last_success_at": latest_success.finished_at if latest_success else None}

    workflow_names = {
        "gmail_digest": "AutoraX Daily Digest (Email)",
        "strategy_followup": "WF-14 Approved strategy planning handoff",
        "website_test_followup": "WF-15 Website test-case follow-up",
        "telegram_test": "WF-16 Telegram connection test",
        "order_processing": ORDER_WORKFLOW,
        "telegram_alerts": "WF-18 HIGH-risk Telegram review alerts",
        "rag_ingestion": "RAG_autorax",
    }
    workflows = {key: workflow_summary(name) for key, name in workflow_names.items()}
    completed = sum(row.status in ("succeeded", "failed") for row in executions)
    succeeded = sum(row.status == "succeeded" for row in executions)
    failed = sum(row.status == "failed" for row in executions)
    success_rate = round(100 * succeeded / completed, 1) if completed else None

    twin_recommendations = db.execute(select(DisruptionRecommendation.status, func.count()).where(or_(
        DisruptionRecommendation.created_at >= since, DisruptionRecommendation.reviewed_at >= since
    )).group_by(DisruptionRecommendation.status)).all()
    recommendation_counts = {"pending_review": 0, "approved": 0, "rejected": 0}
    recommendation_counts.update({status: count for status, count in twin_recommendations})
    selected_count = db.scalar(select(func.count()).select_from(StrategySelection).where(
        StrategySelection.updated_at >= since)) or 0
    simulation_runs = db.scalar(select(func.count()).select_from(ScenarioRun).where(
        ScenarioRun.created_at >= since)) or 0

    def notify_run_count(workflow: str, stage: str) -> int:
        return sum(row.workflow == workflow and row.status == "succeeded" and row.stage == stage for row in executions)

    legacy_operational_telegram = db.scalar(
        select(func.count()).select_from(WorkflowExecution)
        .join(Event, Event.event_id == WorkflowExecution.event_id)
        .where(WorkflowExecution.started_at >= since,
               WorkflowExecution.workflow == workflow_names["website_test_followup"],
               WorkflowExecution.status == "succeeded",
               WorkflowExecution.stage == "planner_notified",
               Event.data_class == "operational_input",
               *event_filters)
    ) or 0
    operational_telegram = telegram_by_class.get("operational_input", 0) or legacy_operational_telegram
    gmail_sent = notify_run_count(workflow_names["gmail_digest"], "gmail_sent")
    telegram_test_sent = notify_run_count(workflow_names["telegram_test"], "message_delivered")
    digest_last = workflows["gmail_digest"]
    recent_activity = []
    linked_ids = [row.event_id for row in executions[:20] if row.event_id]
    event_origins = dict(db.execute(select(Event.event_id, Event.data_class).where(
        Event.event_id.in_(linked_ids))).all()) if linked_ids else {}
    for row in executions[:20]:
        origin = "unattributed"
        if row.event_id:
            origin = event_origins.get(row.event_id, "unattributed")
        elif row.workflow in ("WF-1 Replay pipeline", "backend_pipeline_v1"):
            origin = settings.replay_data_class
        elif row.workflow.startswith("WF-14"):
            origin = "digital_twin_simulation"
        elif row.workflow.startswith("WF-15"):
            origin = "operational_input"
        elif row.workflow == workflow_names["gmail_digest"]:
            origin = "cross_provenance_digest"
        elif row.workflow.startswith("WF-16"):
            origin = "telegram_test"
        recent_activity.append({"execution_id": row.execution_id, "workflow": row.workflow,
            "status": row.status, "stage": row.stage, "started_at": row.started_at,
            "finished_at": row.finished_at, "event_id": row.event_id, "data_origin": origin})

    processed_total = sum(bucket["processed"] for bucket in shipment_metrics.values())
    risk_total = sum(bucket["risks_detected"] for bucket in shipment_metrics.values())
    return {
        "period_days": days, "since": since, "shipment_status_filter": shipment_status,
        "model_version": predictor.meta["model_version"],
        "shipments": {
            "total_processed": processed_total, "risks_detected": risk_total,
            "historical_replay": shipment_metrics.get("real_historical_benchmark", {}),
            "synthetic_test": shipment_metrics.get("synthetic_test", {}),
            "operational_shipments": shipment_metrics.get("operational_input", {}),
        },
        "notifications": {
            "telegram_delivered": {"historical_replay": telegram_by_class.get("real_historical_benchmark", 0),
                "synthetic_test": telegram_by_class.get("synthetic_test", 0),
                "operational_shipments": operational_telegram, "test_messages": telegram_test_sent},
            "gmail_reports_delivered": gmail_sent,
            "last_gmail_report": {"last_attempt_status": digest_last["last_status"],
                "last_attempt_at": digest_last["last_run_at"], "last_delivered_at": digest_last["last_success_at"]},
        },
        "strategies": {"selected": selected_count, "approved": recommendation_counts["approved"],
            "pending": recommendation_counts["pending_review"], "rejected": recommendation_counts["rejected"],
            "simulated_strategy_runs": simulation_runs,
            "applied": None, "applied_unavailable_reason": "No live shipment execution integration confirms an applied strategy."},
        "automation": {"total_recorded": len(executions), "succeeded": succeeded, "failed": failed,
            "success_rate_pct": success_rate, "time_saved_minutes": None,
            "time_saved_unavailable_reason": "No approved time-per-task baseline is configured."},
        "workflows": workflows, "recent_activity": recent_activity,
        "filter_note": "The shipment-status filter applies to shipment and linked-notification counts. Workflow and Digital Twin counts use the selected date window.",
    }
