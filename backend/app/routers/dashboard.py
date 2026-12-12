"""Read models for the dashboard: risk queue with tiers, review queue, model evaluation, and supplier alternates.

Read-only. The historical label is never returned; scores are benchmark-model risk scores, not probabilities.
"""
import csv
from functools import lru_cache
import json
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..errors import ApiError
from ..models import Alert, Event, Outcome, Prediction, Recommendation, recovery_cases, handoffs
from ..predictor import get_predictor
from ..replay import CASTS, _coerce
from ..schemas import FeaturesV1, RecommendationOut
from ..twin import DATA_MODE, DISCLOSURE, data

router = APIRouter(prefix="/v1", tags=["dashboard"])
Tier = Literal["HIGH", "MEDIUM", "LOW"]


class BenchmarkScore(BaseModel):
    source_row: int
    category: str
    shipping_mode: str
    tier: Tier
    risk_score: float


@router.get("/risk-queue/dataco-sample")
@lru_cache(maxsize=1)
def dataco_sample() -> list[BenchmarkScore]:
    """Score a fixed historical benchmark sample without writing order or replay data."""
    sample = Path(__file__).resolve().parents[1] / "dataco_benchmark_sample.csv"
    predictor = get_predictor()
    with sample.open(encoding="utf-8", newline="") as csv_file:
        results = []
        for number, row in enumerate(csv.DictReader(csv_file), start=1):
            features = FeaturesV1.model_validate({
                key: _coerce(row.get(key), cast) for key, cast in CASTS.items()
            })
            score = predictor.predict(features.model_dump())
            results.append(BenchmarkScore(
                source_row=number, category=features.category_name, shipping_mode=features.shipping_mode,
                tier=score["tier"], risk_score=score["risk_score"],
            ))
    return results


@router.get("/approval-backlog")
def approval_backlog(db: Session = Depends(get_db)) -> dict:
    """Count all pending shipment reviews independently of the paginated detail list."""
    count, oldest = db.execute(
        select(func.count(), func.min(Recommendation.created_at))
        .where(Recommendation.status == "pending_review")
    ).one()
    return {"pending_approvals": count, "oldest_created_at": oldest}


def _queue_item(ev: Event, score: float, scored_at, tier: str) -> dict:
    return {"event_id": ev.event_id, "source_record_id": ev.source_record_id,
            "order_name": ev.features.get("product_name") or ev.features.get("order_name"),
            "status": ev.status, "status_reason": ev.status_reason,
            "data_class": ev.data_class, "shipping_mode": ev.features.get("shipping_mode", ""),
            "market": ev.features.get("market"), "order_region": ev.features.get("order_region"),
            "category_name": ev.features.get("category_name"), "risk_score": score,
            "tier": tier, "scored_at": scored_at}


@router.get("/risk-queue")
def risk_queue(tier: Tier | None = None, shipping_mode: str | None = None,
               limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
               db: Session = Depends(get_db), search: Annotated[str, Query(max_length=120)] = "",
               source: Literal["operational_input","real_historical_benchmark","synthetic_test"] | None = None,
               sort: Literal["risk","newest","reference"] = "risk") -> dict:
    """Scored events, highest tier then highest score first, with recommendation/alert/outcome status."""
    p = get_predictor()
    rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    thresholds = getattr(p, "thresholds", None)
    query = (select(Event, Prediction.risk_score, Prediction.created_at)
             .join(Prediction, Prediction.event_id == Event.event_id)
             .where(Prediction.model_version == p.meta["model_version"]))
    if search:
        fields = [Event.event_id,Event.source_record_id,Event.order_metadata["order_name"].as_string(),
                  *(Event.features[k].as_string() for k in ("product_name","order_name","market","order_region","category_name","shipping_mode"))]
        query = query.where(or_(*(field.icontains(search,autoescape=True) for field in fields)))
    if source:
        query = query.where(Event.data_class==source)
    if thresholds:
        mode_expr = Event.features["shipping_mode"].as_string()
        high_cases = [(and_(mode_expr == name, Prediction.risk_score >= val["high"]), 0)
                      for name, val in thresholds.items() if name != "default"]
        med_cases = [(and_(mode_expr == name, Prediction.risk_score >= val["medium"]), 1)
                     for name, val in thresholds.items() if name != "default"]
        default_t = thresholds.get("default", {"high": 1.0, "medium": 1.0})
        known_modes = [name for name in thresholds if name != "default"]
        unknown_mode = or_(mode_expr.is_(None), mode_expr.not_in(known_modes)) if known_modes else True
        fallback_high = (and_(unknown_mode, Prediction.risk_score >= default_t["high"]), 0)
        fallback_med = (and_(unknown_mode, Prediction.risk_score >= default_t["medium"]), 1)
        tier_rank = case(*high_cases, fallback_high, *med_cases, fallback_med, else_=2)
        base_q = query
        if shipping_mode:
            base_q = base_q.where(mode_expr == shipping_mode)
        if tier:
            base_q = base_q.where(tier_rank == rank[tier])
        total = db.scalar(select(func.count()).select_from(base_q.subquery())) or 0
        order = (Prediction.created_at.desc(),Event.event_id) if sort=="newest" else (
            (Event.source_record_id,Event.event_id) if sort=="reference" else (tier_rank,Prediction.risk_score.desc(),Event.event_id))
        rows = db.execute(base_q.order_by(*order)
                          .offset(offset).limit(limit)).all()
        page = [_queue_item(ev, score, scored_at, p.tier(score, ev.features.get("shipping_mode", "")))
                for ev, score, scored_at in rows]
    else:
        rows = db.execute(query).all()
        items = []
        for ev, score, scored_at in rows:
            mode = ev.features.get("shipping_mode", "")
            t = p.tier(score, mode)
            if (tier and t != tier) or (shipping_mode and mode != shipping_mode):
                continue
            items.append(_queue_item(ev, score, scored_at, t))
        items.sort(key=lambda i: (rank[i["tier"]], -i["risk_score"], i["event_id"]))
        if sort=="reference":
            items.sort(key=lambda i:(i["source_record_id"],i["event_id"]))
        elif sort=="newest":
            items.sort(key=lambda i:(-i["scored_at"].timestamp(),i["event_id"]))
        total = len(items)
        page = items[offset:offset + limit]
    ids = [i["event_id"] for i in page]
    latest_cases = {}
    if ids:
        latest_cases = {event_id:dict(reviewer_id=reviewer,deadline=deadline,state=state,intervention=intervention)
            for event_id,reviewer,deadline,state,intervention in db.execute(select(Recommendation.event_id,
                recovery_cases.c.reviewer_id,recovery_cases.c.deadline,recovery_cases.c.state,handoffs.c.state)
                .join(recovery_cases,Recommendation.recommendation_id==recovery_cases.c.recommendation_id)
                .outerjoin(handoffs,handoffs.c.recommendation_id==recovery_cases.c.recommendation_id)
                .where(Recommendation.event_id.in_(ids)).order_by(Recommendation.created_at,Recommendation.recommendation_id))}
        recs = {r.event_id: r.status for r in db.scalars(
            select(Recommendation).where(Recommendation.event_id.in_(ids))
            .order_by(Recommendation.created_at, Recommendation.recommendation_id))}
        alerts = {a.event_id: a.status for a in db.scalars(
            select(Alert).where(Alert.event_id.in_(ids))
            .order_by(Alert.created_at, Alert.alert_id))}
        outs = {o.event_id: o.outcome for o in db.scalars(select(Outcome).where(Outcome.event_id.in_(ids)))}
    else:
        recs, alerts, outs = {}, {}, {}
    for i in page:
        i.update(recovery=latest_cases.get(i["event_id"]),recommendation_status=recs.get(i["event_id"]), alerted=i["event_id"] in alerts,
                 alert_status=alerts.get(i["event_id"]),
                 outcome=outs.get(i["event_id"]))
    return {"items": page, "total": total, "limit": limit, "offset": offset, "data_mode": "mixed",
            "data_classes": ["real_historical_benchmark", "synthetic_test", "operational_input"],
            "model_version": p.meta["model_version"],
            "score_interpretation": "benchmark-model risk score; not a probability"}


@router.get("/recommendations", response_model=list[RecommendationOut])
def list_recommendations(status: Literal["pending_review", "approved", "rejected"] | None = None,
                         limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    q = select(Recommendation, Event).join(Event, Event.event_id == Recommendation.event_id)
    if status:
        q = q.where(Recommendation.status == status)
    rows = db.execute(q.order_by(Recommendation.created_at).limit(limit)).all()
    output = []
    for recommendation, event in rows:
        output.append({**RecommendationOut.model_validate(recommendation).model_dump(), "order_context": {
            "data_class": event.data_class,
            "category": event.features.get("category_name"),
            "order_name": event.features.get("product_name") or event.features.get("order_name"),
            "customer_group": event.features.get("customer_segment"),
            "shipping_method": event.features.get("shipping_mode"),
            "destination": event.features.get("order_region"),
            "received_at": event.ingested_at,
        }})
    return output


@router.get("/models/evaluation")
def model_evaluation() -> dict:
    """Final evaluation written by `python -m ml.final_test` next to the model (validation + one-time test)."""
    path = Path(settings.model_dir) / "test_eval.json"
    if not path.is_file():
        raise ApiError(404, "evaluation_not_found", "run python -m ml.final_test to produce test_eval.json")
    return json.loads(path.read_text())


class AlternatesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=64)


@router.post("/chat/alternates")
def alternates(body: AlternatesIn) -> dict:
    """Qualified suppliers for a product, ranked by assumed lead time then cost (Lane B, simulation data)."""
    t = data.tables()
    routes = [r for r in t["routes"] if r["product_id"] == body.product_id and r["route_role"] in
              ("primary", "alternate")]
    if not routes:
        raise ApiError(404, "product_not_found", "no supplier routes for this product", {"product_id": body.product_id})
    cost = {c["entity_id"]: data.num(c["amount_assumed"]) for c in t["costs"] if c["cost_type"] == "unit_purchase"}
    rows = [{"supplier_id": r["from_node_id"], "role": r["route_role"],
             "lead_time_days_assumed": data.num(r["lead_time_days_assumed"]),
             "capacity_units_per_day_assumed": data.num(r["capacity_units_per_day_assumed"]),
             "unit_cost_usd_assumed": cost.get(f"{r['from_node_id']}|{body.product_id}"),
             "route_risk_score_assumed": data.num(r["route_risk_score_assumed"])} for r in routes]
    rows.sort(key=lambda r: (r["role"] != "primary", r["lead_time_days_assumed"], r["unit_cost_usd_assumed"] or 0))
    return {"product_id": body.product_id, "suppliers": rows, "data_mode": DATA_MODE, "disclosure": DISCLOSURE,
            "note": "Supplier attributes are assumptions from the data pack; availability is not live."}
