"""API contracts (v1). Change only together with P2/P4/P5/P6 consumers."""
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, StrictInt, ValidationError

DataClass = Literal["real_historical_benchmark", "synthetic_test", "operational_input"]
EventStatus = Literal["pending", "predicted", "analyzed", "failed", "quarantined"]
EvidenceStatus = Literal["sufficient", "partial", "missing", "conflicting"]

EVENT_CONTRACT_VERSION = "1.1.0"
FEATURE_SCHEMA_VERSION = "1.0.0-provisional"
ID = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:\-]+$")
Text = Annotated[str, Field(max_length=80)]  # dataset strings are <= 38 chars; bounds LLM prompt size


class FeaturesV1(BaseModel):
    """features object of the P1 event contract v1 (05_ML_Feature_Schema_v1_provisional.json)."""
    model_config = ConfigDict(extra="forbid")

    scheduled_shipping_days: StrictInt = Field(ge=0)
    category_name: Text
    customer_country: Text
    customer_segment: Text
    customer_state: Text
    department_name: Text
    market: Text
    order_country: Text
    order_region: Text
    order_state: Text
    order_year: StrictInt
    order_month: StrictInt = Field(ge=1, le=12)
    order_day_of_week: StrictInt = Field(ge=0, le=6)
    order_hour: StrictInt = Field(ge=0, le=23)
    product_category_id: StrictInt
    product_card_id: StrictInt
    product_price: float = Field(ge=0, allow_inf_nan=False)
    item_quantity: StrictInt = Field(ge=1)
    item_discount_rate: float = Field(ge=0, le=1)
    shipping_mode: Text


def feature_errors(features: dict) -> list[str]:
    try:
        FeaturesV1.model_validate(features)
        return []
    except ValidationError as e:
        return [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]


class OrderMetadata(BaseModel):
    """Optional recorded business fields kept outside the model feature contract."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    order_name: str | None = Field(None, min_length=1, max_length=160)
    order_description: str | None = Field(None, min_length=1, max_length=600)
    supplier_id: str | None = Field(None, min_length=1, max_length=120)
    upstream_event_ids: list[Annotated[str, ID]] | None = Field(None, max_length=50)
    supplier_name: str | None = Field(None, min_length=1, max_length=160)
    product_name: str | None = Field(None, min_length=1, max_length=160)
    order_value: float | None = Field(None, ge=0, allow_inf_nan=False)


class EventIn(BaseModel):
    """Envelope from P1 06_AutoraX_Event_Data_Contract_v1.json. Features are checked separately
    (feature_errors) so replay can quarantine bad rows instead of dropping them."""
    model_config = ConfigDict(extra="forbid")

    event_id: str = ID
    source_dataset: str = Field(min_length=1, max_length=80)
    source_record_id: str = Field(min_length=1, max_length=120)
    event_type: Literal["shipment_risk_check"] = "shipment_risk_check"
    event_time: datetime | None = None
    data_class: DataClass
    features: dict[str, Any] = Field(min_length=1)
    order_metadata: OrderMetadata | None = None
    target_late_delivery: Literal[0, 1] | None = None


class ShipmentAnalyzeIn(BaseModel):
    """User-entered shipment facts; every model feature is explicit and validated."""
    model_config = ConfigDict(extra="forbid")

    shipment_reference: str = Field(min_length=1, max_length=120)
    order_datetime: datetime
    features: FeaturesV1
    order_metadata: OrderMetadata | None = None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: str
    event_type: str
    source_dataset: str
    source_record_id: str
    event_time: datetime | None
    ingested_at: datetime
    data_class: DataClass
    schema_version: str
    features: dict[str, Any]
    payload_hash: str
    status: EventStatus
    status_reason: str | None


class EventIngestResult(BaseModel):
    event_id: str
    created: bool
    payload_hash: str


class StatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: EventStatus
    reason: str | None = Field(default=None, max_length=2000)


class PredictionIn(BaseModel):
    """P2 prediction response, forwarded unchanged by n8n. Accepts `prediction` (P1 handoff contract)
    or `predicted_class` (project outline)."""
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    event_id: str = ID
    predicted_class: Literal[0, 1] = Field(validation_alias=AliasChoices("predicted_class", "prediction"))
    risk_score: float = Field(ge=0, le=1)
    threshold: float | None = Field(default=None, ge=0, le=1)
    score_interpretation: str = "not necessarily calibrated"
    model_name: str | None = Field(default=None, max_length=80)
    model_version: str = Field(min_length=1, max_length=64)
    feature_schema_version: str = Field(min_length=1, max_length=32)
    target_name: str = "target_late_delivery"
    warnings: list[str] = []


class PredictionOut(PredictionIn):
    model_config = ConfigDict(from_attributes=True)

    prediction_id: str
    created_at: datetime


class RecommendationIn(BaseModel):
    """Body = the P5 LLM recovery output (outline section 8) plus linkage fields."""
    model_config = ConfigDict(extra="forbid")

    event_id: str | None = None  # optional echo; must match the path if sent
    prediction_id: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=120)
    confidence_note: str | None = None
    evidence_status: EvidenceStatus
    risk_summary: str = Field(min_length=1)
    likely_contributing_factors: list[dict[str, Any]] = []
    recommended_actions: list[dict[str, Any]] = []
    required_follow_up: list[Any] = []
    evidence_used: list[Any] = []
    missing_information: list[Any] = []


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    recommendation_id: str
    event_id: str
    order_context: dict[str, Any] | None = None
    prediction_id: str | None
    evidence_status: str
    risk_summary: str
    payload: dict[str, Any]
    status: str
    created_at: datetime


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer: str = Field(min_length=1, max_length=120)
    decision: Literal["approved", "rejected"]
    reason: str | None = Field(default=None, max_length=2000)


class ReviewOut(ReviewIn):
    model_config = ConfigDict(from_attributes=True)

    review_id: str
    recommendation_id: str
    created_at: datetime
    follow_up_status: str | None = None
    execution_performed: bool = False


class EventDetail(BaseModel):
    event: EventOut
    predictions: list[PredictionOut]
    recommendations: list[RecommendationOut]


class EventPage(BaseModel):
    items: list[EventOut]
    total: int
    limit: int
    offset: int


class WorkflowExecutionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: str = ID
    workflow: str = Field(min_length=1, max_length=80)
    workflow_version: str | None = None
    event_id: str | None = None
    status: Literal["running", "succeeded", "failed", "retrying"]
    stage: str | None = Field(default=None, max_length=80)
    error_code: str | None = Field(default=None, max_length=80)
    finished_at: datetime | None = None


class WorkflowExecutionOut(WorkflowExecutionIn):
    model_config = ConfigDict(from_attributes=True)

    started_at: datetime


class AlertIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = ID
    channel: Literal["telegram", "email", "dashboard"]
    idempotency_key: str = Field(min_length=1, max_length=120)


class AlertResult(BaseModel):
    alert_id: str
    duplicate: bool  # true = already queued/sent; delivery state is available from the alert queue


class AlertDeliveryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_ids: list[str] = Field(min_length=1, max_length=500)
    claim_tokens: dict[str, str] = Field(default_factory=dict)
    provider_message_ids: dict[str, str] = Field(default_factory=dict)


class TelegramQueueIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = ID


class TelegramConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_token: str = Field(min_length=1, max_length=36)
    provider_message_id: str | None = Field(None, max_length=80)


class TelegramFailureIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_token: str = Field(min_length=1, max_length=36)
    error: str = Field(min_length=1, max_length=1000)
    retry_after_seconds: int | None = Field(None, ge=1, le=86400)


class AlertQueueItem(BaseModel):
    alert_id: str
    event_id: str
    source_record_id: str
    category_name: str | None = None
    data_class: DataClass
    status: Literal["pending"]


class ReplayBatch(BaseModel):
    batch_token: str | None
    dataset_fingerprint: str
    position: int
    total_rows: int
    events: list[EventOut]
    exhausted: bool


class ReplayCommit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_token: str


class CursorState(BaseModel):
    name: str
    dataset_fingerprint: str
    position: int
    total_rows: int
    pending_batch_token: str | None


class PredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str | None = Field(None, min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:\-]+$")
    features: FeaturesV1


class PredictResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    event_id: str | None
    predicted_class: Literal[0, 1]
    risk_score: float
    tier: Literal["LOW", "MEDIUM", "HIGH"]
    score_interpretation: str = "benchmark-model risk score; not necessarily calibrated"
    model_version: str
    feature_schema_version: str
    warnings: list[str]


class ModelInfo(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_version: str
    model_type: str
    feature_schema_version: str
    dataset_sha256: str
    trained_utc: str
    thresholds: dict[str, dict[str, float]]
    validation_metrics: dict[str, Any]
