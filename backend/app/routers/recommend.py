"""Phase 3 API: policy-grounded recovery recommendations for HIGH-tier orders, and policy chat.

Nothing here executes an action: recommendations are stored as pending_review for a human (LD-8).
"""
import hashlib

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import ApiError
from ..models import Event, Prediction
from ..models import Recommendation as RecRow
from ..predictor import get_predictor
from ..rag import indexer
from ..recommend import service
from ..recommend.schema import Recommendation
from ..schemas import FeaturesV1

router = APIRouter(prefix="/v1", tags=["recommendations"])

# Policy S5 required response for tiers that get no recommendation ([X] from config/policy_params.yaml).
S5 = {"LOW": "No action. Record the score and tier.",
      "MEDIUM": "Add to watchlist. Planner checks order readiness (stock allocated, picked, handed to carrier) "
                "and rechecks. Review within {X} hours{demo}."}
LD5 = " Same Day and First Class orders have a tight window and are reviewed first (LD-5)."


def s5_response(tier: str, mode: str, params: dict) -> str:
    """S5 text; the demo label only while policy_params says demo_values, plus the LD-5 priority note."""
    demo = " (demo value)" if params.get("demo_values", True) else ""
    text = S5[tier].format(X=params.get("review_hours", {}).get("medium_X", "[X]"), demo=demo)
    return text + (LD5 if tier == "MEDIUM" and mode in ("Same Day", "First Class") else "")


class GenerateIn(BaseModel):
    event_id: str | None = Field(None, min_length=1, max_length=80)
    features: FeaturesV1 | None = None
    persist: bool = True

    @model_validator(mode="after")
    def _one_source(self):
        if (self.event_id is None) == (self.features is None):
            raise ValueError("send exactly one of event_id or features")
        return self


class GenerateOut(BaseModel):
    recommendation_id: str | None
    event_id: str | None
    tier: str
    risk_score: float
    recommendation: Recommendation


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


def _key(event_id: str, model_version: str, policy_version: str) -> str:
    """One recommendation per event/model/policy, whoever generated it (LLM or fallback)."""
    key = f"{event_id}:{model_version}:policy-{policy_version}"
    return key if len(key) <= 120 else hashlib.sha256(key.encode()).hexdigest()


def _existing(db: Session, key: str) -> RecRow | None:
    return db.scalar(select(RecRow).where(RecRow.idempotency_key == key))


@router.post("/recommendations/generate", response_model=GenerateOut, status_code=201)
def generate(body: GenerateIn, response: Response, db: Session = Depends(get_db)):
    data_class = "real_historical_benchmark"
    ev = None
    if body.event_id is not None:
        ev = db.get(Event, body.event_id)
        if ev is None:
            raise ApiError(404, "event_not_found", "event not found", {"event_id": body.event_id})
        if ev.status == "quarantined":
            raise ApiError(409, "event_quarantined", "quarantined events cannot receive recommendations")
        try:
            features = FeaturesV1.model_validate(ev.features).model_dump()
        except ValidationError as e:
            raise ApiError(422, "invalid_features", "stored event features fail schema v1",
                           [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()])
        data_class = ev.data_class
    else:
        features = body.features.model_dump()
    p = get_predictor()
    if reasons := p.manual_review_reasons(features):
        raise ApiError(409, "manual_review", "unusual or invalid order: send to manual review, no recommendation "
                       "is generated (policy LD-17)", {"rule_id": "LD-17", "reasons": reasons})
    out, model_version = p.predict(features), p.meta["model_version"]
    tier, score = out["tier"], out["risk_score"]
    params = service.load_params()
    if tier != "HIGH":
        raise ApiError(409, "not_high_tier", "recommendations are generated only for HIGH-tier orders (policy S5)",
                       {"tier": tier, "required_response": s5_response(tier, features["shipping_mode"], params)})
    persist = body.persist and body.event_id is not None
    key = _key(body.event_id, model_version, str(params.get("policy_version", ""))) if persist else ""
    if persist:  # cheap pre-check so a re-run does not call the LLM again
        row = _existing(db, key)
        if row is not None:
            if ev is not None and ev.status in ("pending", "predicted", "failed"):
                ev.status, ev.status_reason = "analyzed", None
                db.commit()
            response.status_code = 200
            return GenerateOut(recommendation_id=row.recommendation_id, event_id=body.event_id, tier=tier,
                               risk_score=score, recommendation=Recommendation.model_validate(row.payload))
    indexer.ensure_indexed(db, service.policy_path())
    rec = service.generate(db, features=features,
                           prediction={"risk_score": score, "tier": tier, "model_version": model_version},
                           data_class=data_class)
    if not persist:
        response.status_code = 200
        return GenerateOut(recommendation_id=None, event_id=body.event_id, tier=tier, risk_score=score,
                           recommendation=rec)
    row = _existing(db, key)
    if row is None:
        pred = db.scalar(select(Prediction.prediction_id).where(Prediction.event_id == body.event_id,
                                                               Prediction.model_version == model_version))
        row = RecRow(event_id=body.event_id, prediction_id=pred, idempotency_key=key, risk_summary=rec.risk_summary,
                     evidence_status=rec.evidence_status, payload=rec.model_dump(mode="json"))
        db.add(row)
        if ev is not None:
            ev.status, ev.status_reason = "analyzed", None
        try:
            if ev is not None and ev.data_class == "operational_input":
                from ..recovery import open_case
                db.flush()
                open_case(db, row, ev)
            db.commit()
        except IntegrityError:  # concurrent duplicate
            db.rollback()
            row = _existing(db, key)
            response.status_code = 200
    else:
        if ev is not None and ev.status in ("pending", "predicted", "failed"):
            ev.status, ev.status_reason = "analyzed", None
            db.commit()
        response.status_code = 200
    return GenerateOut(recommendation_id=row.recommendation_id, event_id=body.event_id, tier=tier, risk_score=score,
                       recommendation=Recommendation.model_validate(row.payload))


@router.post("/chat")
def chat(body: ChatIn, db: Session = Depends(get_db)) -> dict:
    indexer.ensure_indexed(db, service.policy_path())
    return service.answer_question(db, body.message)
