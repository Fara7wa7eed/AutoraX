"""Late-delivery risk scoring (policy LD-1 tiers). Scores only; stores nothing and executes nothing."""
from fastapi import APIRouter

from ..predictor import get_predictor
from ..schemas import ModelInfo, PredictRequest, PredictResponse

router = APIRouter(prefix="/v1", tags=["prediction"])


@router.post("/predict/late-delivery", response_model=PredictResponse)
def predict_late_delivery(body: PredictRequest):
    p = get_predictor()
    out = p.predict(body.features.model_dump())
    return PredictResponse(event_id=body.event_id, model_version=p.meta["model_version"],
                           feature_schema_version=p.meta["feature_schema_version"], **out)


@router.get("/models", response_model=list[ModelInfo])
def list_models():
    p = get_predictor()
    m = p.meta
    return [ModelInfo(model_version=m["model_version"], model_type=m["model_type"],
                      feature_schema_version=m["feature_schema_version"], dataset_sha256=m["dataset_sha256"],
                      trained_utc=m["trained_utc"], thresholds=p.thresholds,
                      validation_metrics=m["candidates"][m["model_type"]]["validation@0.5"])]
