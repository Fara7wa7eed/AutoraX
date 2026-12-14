import hashlib
import uuid
import csv
import io
import re
from datetime import timezone

from fastapi import Header, BackgroundTasks, APIRouter, Depends, Query, Response
from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..config import settings
from ..errors import ApiError
from ..review_sync import notify_review_sync
from ..approval_followup import trigger_approval_followup
from ..operational_followup import trigger_operational_followup
from ..events_service import ingest_event, payload_hash
from ..models import ActionReview, DisruptionRecommendation, Event, Prediction, Recommendation, reviewers
from ..predictor import get_predictor
from ..recommend import service as recommendation_service
from .recommend import s5_response
from .ops import require_admin
from ..schemas import (DataClass, EventDetail, EventIn, EventIngestResult, EventOut, EventPage, EventStatus,
                       FeaturesV1, OrderMetadata, ShipmentAnalyzeIn,
                       PredictionIn, PredictionOut, RecommendationIn, RecommendationOut, ReviewIn, ReviewOut,
                       StatusUpdate, feature_errors)

router = APIRouter(prefix="/v1", tags=["events"])


def _event_or_404(db: Session, event_id: str) -> Event:
    ev = db.get(Event, event_id)
    if ev is None:
        raise ApiError(404, "event_not_found", "event not found", {"event_id": event_id})
    return ev


@router.post("/events", response_model=EventIngestResult, status_code=201,
             responses={200: {"description": "Already stored with identical payload"}, 409: {}})
def create_event(body: EventIn, response: Response, db: Session = Depends(get_db)):
    if errs := feature_errors(body.features):
        raise ApiError(422, "invalid_features", "features do not match event contract v1", errs)
    row, created = ingest_event(db, body)
    db.commit()
    if not created:
        response.status_code = 200
    return EventIngestResult(event_id=row.event_id, created=created, payload_hash=row.payload_hash)


@router.post("/shipments/analyze", status_code=201)
def analyze_shipment(body: ShipmentAnalyzeIn, response: Response, db: Session = Depends(get_db)) -> dict:
    """Record and assess an explicitly supplied shipment using compatible existing services."""
    return _analyze_shipment(body, response, db, dispatch=True)


def _analyze_shipment(body, response, db, *, dispatch, demonstration=False):
    from ..tracking import DEMO_DATASET

    dataset = DEMO_DATASET if demonstration else "operational_shipments"
    data_class = "synthetic_test" if demonstration else "operational_input"
    ref = body.shipment_reference.strip()
    if not ref:
        raise ApiError(422, "missing_reference", "Enter a shipment reference.")
    existing = db.scalar(select(Event).where(Event.source_dataset == dataset,
                                             Event.source_record_id == ref).with_for_update())
    submitted_time = body.order_datetime
    event_body = EventIn(event_id=existing.event_id if existing else str(uuid.uuid5(
        uuid.NAMESPACE_URL, f"autorax:{dataset}:{ref}")), source_dataset=dataset,
        source_record_id=ref, event_time=submitted_time,
        data_class=data_class, features=body.features.model_dump(), order_metadata=body.order_metadata)
    if submitted_time.tzinfo:
        submitted_time = submitted_time.astimezone(timezone.utc)
    if existing is not None:
        stored_time = existing.event_time
        if stored_time and stored_time.tzinfo:
            stored_time = stored_time.astimezone(timezone.utc).replace(tzinfo=None)
        metadata = body.order_metadata.model_dump() if body.order_metadata else None
        if metadata is not None and metadata.get("upstream_event_ids") is None and existing.order_metadata is not None:
            if "upstream_event_ids" not in existing.order_metadata:
                metadata.pop("upstream_event_ids")
        same_time = stored_time == submitted_time.replace(tzinfo=None) or existing.payload_hash == payload_hash(event_body)
        if (existing.features != body.features.model_dump() or not same_time
                or existing.order_metadata != metadata):
            raise ApiError(409, "shipment_reference_conflict", "this shipment reference already has different submitted details")
    if errs := feature_errors(event_body.features):
        raise ApiError(422, "invalid_features", "required model features are missing or invalid", errs)
    event, created = (existing, False) if existing else ingest_event(
        db, event_body.model_copy(update={"event_time": submitted_time}))
    if not created:
        response.status_code = 200
    predictor = get_predictor()
    features = body.features.model_dump()
    scored = predictor.predict(features)
    prediction = db.scalar(select(Prediction).where(Prediction.event_id == event.event_id,
                                                    Prediction.model_version == predictor.meta["model_version"]))
    if prediction is None:
        prediction = Prediction(event_id=event.event_id, model_name=predictor.meta.get("model_type"),
            model_version=predictor.meta["model_version"],
            feature_schema_version=predictor.meta["feature_schema_version"], target_name="target_late_delivery",
            predicted_class=scored["predicted_class"], risk_score=scored["risk_score"],
            threshold=None, score_interpretation="benchmark-model risk score; not necessarily calibrated",
            warnings=scored["warnings"])
        db.add(prediction)
        db.flush()
    if event.status in ("pending", "failed"):
        event.status, event.status_reason = "predicted", None

    manual_reasons = predictor.manual_review_reasons(features)
    if manual_reasons:
        event.status, event.status_reason = "quarantined", "Manual review required under LD-17."
        alert = None
        if scored["tier"] == "HIGH" and not demonstration:
            from .ops import _queue_initial_telegram
            alert, _ = _queue_initial_telegram(db, event)
        db.commit()
        follow_up = trigger_operational_followup({"event_id": event.event_id, "data_class": data_class,
            "tier": scored["tier"], "review_state": "manual_review_required", "manual_review_required": True,
            "telegram_alert_queued": alert is not None},
            created=created and dispatch)
        return {"event_id": event.event_id, "created": created, "data_class": data_class,
            "tier": scored["tier"], "risk_score": scored["risk_score"], "warnings": scored["warnings"],
            "review_state": "manual_review_required", "manual_review_reasons": manual_reasons,
            "recommendation_id": None, "recommendation": None, "execution_performed": False,
            "workflow_trigger_status": follow_up}

    recommendation_id = None
    recommendation = None
    required_response = None
    if scored["tier"] == "HIGH":
        params = recommendation_service.load_params()
        key = f"{event.event_id}:{predictor.meta['model_version']}:policy-{params.get('policy_version', '')}"
        if len(key) > 120:
            key = hashlib.sha256(key.encode()).hexdigest()
        existing_rec = db.scalar(select(Recommendation).where(Recommendation.idempotency_key == key))
        if existing_rec is None:
            from ..rag import indexer
            indexer.ensure_indexed(db, recommendation_service.policy_path())
            result = recommendation_service.generate(db, features=features,
                prediction={"risk_score": scored["risk_score"], "tier": scored["tier"],
                            "model_version": predictor.meta["model_version"]}, data_class=event.data_class)
            rec = Recommendation(event_id=event.event_id, prediction_id=prediction.prediction_id,
                idempotency_key=key, risk_summary=result.risk_summary, evidence_status=result.evidence_status,
                payload=result.model_dump(mode="json"))
            db.add(rec)
            db.flush()
            from ..recovery import open_case
            open_case(db, rec, event)
            existing_rec = rec
        event.status = "analyzed"
        recommendation_id = existing_rec.recommendation_id
        recommendation = existing_rec.payload
    else:
        required_response = s5_response(scored["tier"], features["shipping_mode"], recommendation_service.load_params())
    alert = None
    if scored["tier"] == "HIGH" and not demonstration:
        from .ops import _queue_initial_telegram
        alert, _ = _queue_initial_telegram(db, event)
    db.commit()
    follow_up = trigger_operational_followup({"event_id": event.event_id, "data_class": data_class,
        "tier": scored["tier"], "review_state": "recommendation_pending_review" if recommendation_id else "scored",
        "manual_review_required": False, "telegram_alert_queued": alert is not None}, created=created and dispatch)
    return {"event_id": event.event_id, "created": created, "data_class": data_class,
        "tier": scored["tier"], "risk_score": scored["risk_score"], "warnings": scored["warnings"],
        "manual_review_reasons": [],
        "review_state": "recommendation_pending_review" if recommendation_id else "scored",
        "required_response": required_response, "recommendation_id": recommendation_id,
        "recommendation": recommendation, "execution_performed": False,
        "workflow_trigger_status": follow_up}


class ShipmentCsv(BaseModel):
    csv_text: str = Field(min_length=1, max_length=250_000)
    preview: bool = True
    demonstration: bool = False


_CSV_REQUIRED = {"shipment_reference", "order_datetime", *FeaturesV1.model_fields}
_CSV_OPTIONAL = set(OrderMetadata.model_fields) - {"upstream_event_ids"}
_CSV_INTEGER = {key for key, field in FeaturesV1.model_fields.items() if field.annotation is int}
_CSV_TIMESTAMP = TypeAdapter(AwareDatetime)


@router.post("/shipments/import-csv")
def import_shipments_csv(body: ShipmentCsv, db: Session = Depends(get_db), x_admin_token: str = Header("")) -> dict:
    """Read and validate a bounded operational CSV using the single-shipment model contract."""
    if body.demonstration:
        require_admin(x_admin_token)
    reader = csv.reader(io.StringIO(body.csv_text.lstrip("\ufeff")), strict=True)
    try:
        header = [re.sub(r"[\s-]+", "_", name.strip().lower()) for name in next(reader, [])]
        if len(header) != len(set(header)) or set(header) - _CSV_REQUIRED - _CSV_OPTIONAL:
            raise ApiError(422, "invalid_csv_header", "Use the supported headers once each. Download the shipment template.")
        if missing := sorted(_CSV_REQUIRED - set(header)):
            raise ApiError(422, "missing_csv_columns", "Required columns are absent.", missing)
        raw_rows = [row for row in reader if row and any(cell.strip() for cell in row)]
    except csv.Error as exc:
        raise ApiError(422, "invalid_csv", "CSV quoting or row structure is invalid.") from exc
    if not 1 <= len(raw_rows) <= 100:
        raise ApiError(422, "invalid_csv_size", "Choose a CSV with 1 to 100 shipment records.")
    results = []
    seen = set()
    for number, cells in enumerate(raw_rows, start=1):
        result = {"record": number}
        results.append(result)
        if len(cells) != len(header):
            result.update(status="invalid", errors=["Column count differs from the header."])
            continue
        row = dict(zip(header, (cell.strip() for cell in cells)))
        result["reference"] = row["shipment_reference"]
        if absent := sorted(key for key in _CSV_REQUIRED if not row[key]):
            result.update(status="invalid", errors=[f"{key}: value required" for key in absent])
            continue
        features = {key: row[key] for key in FeaturesV1.model_fields}
        for key in _CSV_INTEGER:
            if re.fullmatch(r"[+-]?[0-9]{1,18}", features[key]):
                features[key] = int(features[key])
        try:
            timestamp = _CSV_TIMESTAMP.validate_python(row["order_datetime"])
            metadata = {key: row[key] for key in _CSV_OPTIONAL if row.get(key)}
            shipment = ShipmentAnalyzeIn(shipment_reference=row["shipment_reference"], order_datetime=timestamp,
                                         features=features, order_metadata=metadata or None)
        except ValidationError as exc:
            result.update(status="invalid", errors=[
                f"{'.'.join(str(item) for item in error['loc']) or 'order_datetime'}: {error['msg']}"
                for error in exc.errors()])
            continue
        if shipment.shipment_reference in seen:
            result.update(status="duplicate_in_file", errors=["Shipment reference is repeated in this file."])
            continue
        seen.add(shipment.shipment_reference)
        if body.preview:
            result["status"] = "ready"
            continue
        try:
            saved = _analyze_shipment(shipment, Response(), db, dispatch=False, demonstration=body.demonstration)
        except ApiError as exc:
            db.rollback()
            result.update(status="failed", errors=[exc.message])
            continue
        result.update(status="saved" if saved["created"] else "already_saved", tier=saved["tier"],
                      event_id=saved["event_id"], risk_score=saved["risk_score"])
    return {"preview": body.preview, "rows": results}


@router.get("/events", response_model=EventPage)
def list_events(status: EventStatus | None = None, data_class: DataClass | None = None,
                limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                db: Session = Depends(get_db)):
    q = select(Event)
    if status:
        q = q.where(Event.status == status)
    if data_class:
        q = q.where(Event.data_class == data_class)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(Event.ingested_at.desc(), Event.event_id).limit(limit).offset(offset)).all()
    return EventPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/events/{event_id}", response_model=EventDetail)
def get_event(event_id: str, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    preds = db.scalars(select(Prediction).where(Prediction.event_id == event_id)
                       .order_by(Prediction.created_at.desc())).all()
    recs = db.scalars(select(Recommendation).where(Recommendation.event_id == event_id)
                      .order_by(Recommendation.created_at.desc())).all()
    return EventDetail(event=ev, predictions=preds, recommendations=recs)


@router.patch("/events/{event_id}/status", response_model=EventOut)
def update_status(event_id: str, body: StatusUpdate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    ev.status, ev.status_reason = body.status, body.reason
    db.commit()
    background_tasks.add_task(notify_review_sync, event_id)
    return ev


@router.post("/events/{event_id}/predictions", response_model=PredictionOut, status_code=201)
def save_prediction(event_id: str, body: PredictionIn, response: Response, db: Session = Depends(get_db)):
    if body.event_id != event_id:
        raise ApiError(422, "event_id_mismatch", "body event_id differs from path")
    ev = _event_or_404(db, event_id)
    if ev.status == "quarantined":
        raise ApiError(409, "event_quarantined", "quarantined events cannot receive predictions")

    existing = db.scalar(select(Prediction).where(Prediction.event_id == event_id,
                                                  Prediction.model_version == body.model_version))
    if existing is not None:  # n8n retry: one prediction per event per model version
        response.status_code = 200
        return existing
    pred = Prediction(**body.model_dump())
    db.add(pred)
    if ev.status in ("pending", "failed"):
        ev.status, ev.status_reason = "predicted", None
    db.commit()
    return pred


@router.post("/events/{event_id}/recommendations", response_model=RecommendationOut, status_code=201)
def save_recommendation(event_id: str, body: RecommendationIn, response: Response, db: Session = Depends(get_db)):
    if body.event_id not in (None, event_id):
        raise ApiError(422, "event_id_mismatch", "body event_id differs from path")
    ev = _event_or_404(db, event_id)
    if ev.status == "quarantined":
        raise ApiError(409, "event_quarantined", "quarantined events cannot receive recommendations")
    if body.idempotency_key:
        existing = db.scalar(select(Recommendation).where(Recommendation.idempotency_key == body.idempotency_key))
        if existing is not None:
            if existing.event_id != event_id:
                raise ApiError(409, "idempotency_key_reused", "idempotency key belongs to another event")
            response.status_code = 200
            return existing
    if body.prediction_id:
        pred = db.get(Prediction, body.prediction_id)
        if pred is None or pred.event_id != event_id:
            raise ApiError(422, "prediction_not_for_event", "prediction_id does not belong to this event")

    payload = body.model_dump(exclude={"event_id", "prediction_id", "idempotency_key"})
    rec = Recommendation(event_id=event_id, prediction_id=body.prediction_id, idempotency_key=body.idempotency_key,
                         risk_summary=body.risk_summary, evidence_status=body.evidence_status, payload=payload)
    db.add(rec)
    if ev.data_class == "operational_input":
        from ..recovery import open_case
        db.flush()
        open_case(db, rec, ev)
    ev.status, ev.status_reason = "analyzed", None
    db.commit()
    return rec


@router.post("/recommendations/{recommendation_id}/reviews", response_model=ReviewOut, status_code=201)
def review_recommendation(recommendation_id: str, body: ReviewIn, background_tasks: BackgroundTasks,
                          x_reviewer_token: str = Header(""), db: Session = Depends(get_db),
                          action_index: int = Query(0, ge=0)):
    """Records a human decision only; nothing is executed against suppliers or orders."""
    rec = db.get(Recommendation, recommendation_id, with_for_update=True)
    if rec is None:
        raise ApiError(404, "recommendation_not_found", "recommendation not found")
    operational = db.get(Event, rec.event_id).data_class == "operational_input"
    if operational:
        from ..recovery import decide
        actor = decide(db, rec, body, x_reviewer_token, action_index)
        body = body.model_copy(update={"reviewer": actor})
    elif settings.require_production_config:
        from ..recovery import eligible, reviewer_identity
        actor = reviewer_identity(db, x_reviewer_token)
        if not db.scalar(eligible(rec, db.get(Event, rec.event_id)).where(reviewers.c.reviewer_id == actor)):
            raise ApiError(403, "reviewer_ineligible", "This reviewer lacks the required approval role or region.")
        if rec.status != "pending_review":
            raise ApiError(409, "already_decided", "This recommendation already has a decision.")
        body = body.model_copy(update={"reviewer": actor})
    review = ActionReview(recommendation_id=recommendation_id, **body.model_dump())
    db.add(review)
    rec.status = body.decision
    db.commit()
    background_tasks.add_task(notify_review_sync, rec.event_id)
    follow_up = trigger_approval_followup({"review_type": "shipment_recommendation",
        "recommendation_id": rec.recommendation_id, "event_id": rec.event_id,
        "decision": body.decision, "reviewer": body.reviewer,
        "reason": body.reason}) if body.decision == "approved" and not operational else ("sandbox_queued" if operational and body.decision == "approved" else "not_applicable")
    return {**ReviewOut.model_validate(review).model_dump(mode="json"), "follow_up_status": follow_up,
            "execution_performed": False}


@router.get("/recommendations/{recommendation_id}/reviews", response_model=list[ReviewOut])
def list_reviews(recommendation_id: str, db: Session = Depends(get_db)):
    return db.scalars(select(ActionReview).where(ActionReview.recommendation_id == recommendation_id)
                      .order_by(ActionReview.created_at)).all()


@router.get("/automation/approved-planning/{kind}/{recommendation_id}", dependencies=[Depends(require_admin)])
def approved_planning(kind: str, recommendation_id: str, db: Session = Depends(get_db)):
    if kind == "shipment_recommendation":
        recommendation = db.get(Recommendation, recommendation_id)
        reviewer = db.scalar(select(ActionReview.reviewer).where(
            ActionReview.recommendation_id == recommendation_id, ActionReview.decision == "approved")
            .order_by(ActionReview.created_at.desc()).limit(1))
        strategy = None
    elif kind == "digital_twin":
        recommendation = db.get(DisruptionRecommendation, recommendation_id)
        reviewer = recommendation.reviewer if recommendation else None
        strategy = recommendation.payload.get("selected_strategy_id") if recommendation else None
    else:
        raise ApiError(404, "planning_unavailable", "Unknown planning record.")
    if recommendation is None or recommendation.status != "approved" or not reviewer:
        raise ApiError(409, "approval_required", "An approved decision must exist before planning handoff.")
    return {"recommendation_id": recommendation_id, "reviewer": reviewer, "selected_strategy_id": strategy}
