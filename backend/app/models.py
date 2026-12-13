"""Tables from the project outline section 10 and brief section 6.

The schema is built by the versioned migrations in database/migrations (app/migrate.py), not from these
classes: change both together. tests/test_migrations.py fails if they drift apart.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey, Index, Integer, String, Table, Text,
                        UniqueConstraint, text as sql_text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

operator_accounts = Table("operator_accounts", Base.metadata,
    Column("login", String(120), primary_key=True),
    Column("password_hash", String(180), nullable=False),
    Column("session_hash", String(64), unique=True),
    Column("expires_at", String(40)),
)


automation_trial_budget = Table("automation_trial_budget", Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("expires_at", String(40), nullable=False),
    Column("operations", Integer, nullable=False),
    Column("testing", Integer, nullable=False),
    Column("emergency", Integer, nullable=False),
    Column("scheduled_remaining", Integer, nullable=False),
    Column("reserved", Integer, nullable=False),
)

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


DATA_CLASSES = ("real_historical_benchmark", "synthetic_test", "operational_input")
EVENT_STATUSES = ("pending", "predicted", "analyzed", "failed", "quarantined")
OUTCOMES = ("delivered_on_time", "delivered_late", "cancelled", "unresolved")  # policy LD-7
OUTCOME_SOURCES = ("replay", "real")
DATA_MODES = ("historical_replay", "synthetic", "simulation")  # brief section 4 governance labels


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("source_dataset", "source_record_id", name="uq_events_source"),
        CheckConstraint(f"data_class IN {DATA_CLASSES}", name="ck_events_data_class"),
        CheckConstraint(f"status IN {EVENT_STATUSES}", name="ck_events_status"),
        Index("ix_events_status_ingested", "status", "ingested_at"),
    )

    event_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(80))
    source_dataset: Mapped[str] = mapped_column(String(80))
    source_record_id: Mapped[str] = mapped_column(String(120))
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    data_class: Mapped[str] = mapped_column(String(32))
    # Event contract version (P1 06_AutoraX_Event_Data_Contract_v1.json), set by the server.
    schema_version: Mapped[str] = mapped_column(String(16))
    features: Mapped[dict] = mapped_column(JSONType)
    order_metadata: Mapped[dict | None] = mapped_column(JSONType)
    # Offline label for evaluation only; never returned by the API or sent for prediction.
    target_late_delivery: Mapped[int | None] = mapped_column(Integer)
    payload_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    status_reason: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint("event_id", "model_version", name="uq_predictions_event_model"),
        CheckConstraint("risk_score >= 0 AND risk_score <= 1", name="ck_predictions_score"),
    )

    prediction_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.event_id"), index=True)
    model_name: Mapped[str | None] = mapped_column(String(80))
    model_version: Mapped[str] = mapped_column(String(64))
    feature_schema_version: Mapped[str] = mapped_column(String(32))
    target_name: Mapped[str] = mapped_column(String(64), default="target_late_delivery")
    predicted_class: Mapped[int] = mapped_column(Integer)
    risk_score: Mapped[float] = mapped_column(Float)
    threshold: Mapped[float | None] = mapped_column(Float)
    score_interpretation: Mapped[str] = mapped_column(String(64), default="not necessarily calibrated")
    warnings: Mapped[list] = mapped_column(JSONType, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Recommendation(Base):
    __tablename__ = "recommendations"
    __table_args__ = (Index("ix_recommendations_status_created", "status", "created_at"),)

    recommendation_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.event_id"), index=True)
    prediction_id: Mapped[str | None] = mapped_column(ForeignKey("predictions.prediction_id"))
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    risk_summary: Mapped[str] = mapped_column(Text)
    evidence_status: Mapped[str] = mapped_column(String(16))
    payload: Mapped[dict] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(16), default="pending_review")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ActionReview(Base):
    __tablename__ = "action_reviews"

    review_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    recommendation_id: Mapped[str] = mapped_column(ForeignKey("recommendations.recommendation_id"), index=True)
    reviewer: Mapped[str] = mapped_column(String(120))
    decision: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WorkflowExecution(Base):
    __tablename__ = "workflow_executions"

    execution_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    workflow: Mapped[str] = mapped_column(String(80))
    workflow_version: Mapped[str | None] = mapped_column(String(32))
    event_id: Mapped[str | None] = mapped_column(ForeignKey("events.event_id"), index=True)
    status: Mapped[str] = mapped_column(String(16))
    stage: Mapped[str | None] = mapped_column(String(80))
    error_code: Mapped[str | None] = mapped_column(String(80))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Alert(Base):
    __tablename__ = "alerts"

    alert_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.event_id"), index=True)
    channel: Mapped[str] = mapped_column(String(32))
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default=sql_text("0"))
    reminder_number: Mapped[int] = mapped_column(Integer, default=0, server_default=sql_text("0"))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim_token: Mapped[str | None] = mapped_column(String(36))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_error: Mapped[str | None] = mapped_column(Text)
    provider_message_id: Mapped[str | None] = mapped_column(String(80))


class ReplayCursor(Base):
    """One row per replay stream. A batch is reserved, then committed; the cursor only moves on commit."""
    __tablename__ = "replay_cursors"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    dataset_size: Mapped[int | None] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer, default=0)
    pending_batch_token: Mapped[str | None] = mapped_column(String(36))
    pending_end: Mapped[int | None] = mapped_column(Integer)
    last_committed_token: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Document(Base):
    """One retrievable policy chunk (a rule LD-n or a section block); rebuilt by rag.indexer.reindex."""
    __tablename__ = "documents"

    chunk_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(80), index=True)
    doc_version: Mapped[str] = mapped_column(String(32))
    block_id: Mapped[str] = mapped_column(String(32))
    rule_id: Mapped[str | None] = mapped_column(String(16), index=True)
    section: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list | None] = mapped_column(JSONType)
    embedding_model: Mapped[str | None] = mapped_column(String(80))
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    metadata_json: Mapped[dict] = mapped_column(JSONType, default=dict, server_default=sql_text("'{}'"))
    active: Mapped[bool] = mapped_column(default=True, server_default=sql_text("TRUE"))


class KnowledgeAsset(Base):
    """Document-level processing record; a failed update never replaces the last indexed version."""
    __tablename__ = "knowledge_assets"

    doc_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
    document_type: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="unclassified")
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    provenance: Mapped[str] = mapped_column(String(64), nullable=False, default="user_upload")
    processing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="indexed")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_modified: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class KnowledgeConflictReview(Base):
    """Human disposition of a potential policy conflict; no automated conflict resolution is allowed."""
    __tablename__ = "knowledge_conflict_reviews"
    __table_args__ = (CheckConstraint("decision IN ('confirmed_conflict', 'not_conflict')",
                                      name="ck_knowledge_conflict_decision"),)

    conflict_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    doc_id_a: Mapped[str] = mapped_column(String(80), nullable=False)
    doc_id_b: Mapped[str] = mapped_column(String(80), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    reviewer: Mapped[str] = mapped_column(String(120), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DisruptionRecommendation(Base):
    """Explainable Digital Twin recommendation that remains pending until a planner records a decision."""
    __tablename__ = "disruption_recommendations"
    __table_args__ = (
        CheckConstraint("status IN ('pending_review', 'approved', 'rejected')", name="ck_disruption_recommendation_status"),
        Index("ix_disruption_recommendations_status_created", "status", "created_at"),
    )

    recommendation_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scenario_id: Mapped[str] = mapped_column(String(64), index=True)
    scenario_run_ids: Mapped[dict] = mapped_column(JSONType)
    payload: Mapped[dict] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(24), default="pending_review")
    reviewer: Mapped[str | None] = mapped_column(String(120))
    review_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StrategySelection(Base):
    """A planner's saved simulation choice; selecting a strategy does not approve or execute it."""
    __tablename__ = "strategy_selections"
    __table_args__ = (
        UniqueConstraint("scenario_id", name="uq_strategy_selections_scenario"),
        CheckConstraint("strategy_id IN ('STRAT-00', 'STRAT-01', 'STRAT-02', 'STRAT-03', 'STRAT-04', 'STRAT-05', 'STRAT-06')",
                        name="ck_strategy_selections_strategy"),
        CheckConstraint("status = 'selected'", name="ck_strategy_selections_status"),
        Index("ix_strategy_selections_updated", "updated_at"),
    )

    selection_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scenario_id: Mapped[str] = mapped_column(String(64), nullable=False)
    strategy_id: Mapped[str] = mapped_column(String(32), nullable=False)
    scenario_run_ids: Mapped[dict] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(24), default="selected")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Outcome(Base):
    """LD-7 closure of a HIGH order. source='replay' comes from the historical label and is never a real result."""
    __tablename__ = "outcomes"
    __table_args__ = (
        CheckConstraint(f"outcome IN {OUTCOMES}", name="ck_outcomes_outcome"),
        CheckConstraint(f"source IN {OUTCOME_SOURCES}", name="ck_outcomes_source"),
    )

    outcome_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.event_id"), index=True, unique=True)  # migration 004
    outcome: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(16))
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ScenarioRun(Base):
    """One digital-twin run of a strategy on a scenario (Lane B). Simulation output, never observed data."""
    __tablename__ = "scenario_runs"
    __table_args__ = (
        CheckConstraint(f"data_mode IN {DATA_MODES}", name="ck_scenario_runs_data_mode"),
        Index("ix_scenario_runs_scenario_strategy", "scenario_id", "strategy_id"),
    )

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scenario_id: Mapped[str] = mapped_column(String(64))
    strategy_id: Mapped[str] = mapped_column(String(32))
    seed: Mapped[int] = mapped_column(Integer)
    data_mode: Mapped[str] = mapped_column(String(32), default="simulation", server_default="simulation")
    source_dataset: Mapped[str] = mapped_column(String(120))
    schema_version: Mapped[str] = mapped_column(String(16))
    params: Mapped[dict] = mapped_column(JSONType)
    metrics: Mapped[dict] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OperationalReview(Base):
    """Latest synchronized operational knowledge record per order."""
    __tablename__ = "operational_reviews"

    event_id: Mapped[str] = mapped_column(ForeignKey("events.event_id"), primary_key=True)
    review_id: Mapped[str] = mapped_column(String(36))
    record: Mapped[dict] = mapped_column(JSONType)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class WorkerLease(Base):
    __tablename__ = "worker_leases"
    resource: Mapped[str] = mapped_column(String(160), primary_key=True)
    owner: Mapped[str] = mapped_column(String(36))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

from .recovery_schema import define as define_recovery_tables
reviewers, recovery_cases, handoffs, recovery_history = define_recovery_tables(Base.metadata)

reviewer_profiles = Table("reviewer_profiles", Base.metadata,
    Column("reviewer_id",ForeignKey("recovery_reviewers.reviewer_id"),primary_key=True),
    Column("role",String(32),nullable=False),Column("available",Boolean,nullable=False))

fulfillment_failures=Table("fulfillment_failures",Base.metadata,
    Column("intervention_id",ForeignKey("recovery_handoffs.intervention_id"),primary_key=True),
    Column("attempts",Integer,nullable=False),Column("last_attempt_id",String(36),nullable=False),
    Column("kind",String(32),nullable=False),Column("next_retry",DateTime(timezone=True)),
    Column("updated_at",DateTime(timezone=True),nullable=False))

fulfillment_attempts=Table("fulfillment_attempts",Base.metadata,
    Column("intervention_id",ForeignKey("recovery_handoffs.intervention_id"),primary_key=True),
    Column("attempt_id",String(36),primary_key=True),Column("attempt_number",Integer,nullable=False))

command = Table("incident_command", Base.metadata,
    Column("intervention_id", String(36), primary_key=True),
    Column("owner", String(120), nullable=False),
    Column("status", String(16), nullable=False),
    Column("version", Integer, nullable=False),
    Column("history", Text, nullable=False))

tracking = Table("order_tracking", Base.metadata,
    Column("event_id",String(80),primary_key=True),
    Column("reference",String(120),nullable=False),
    Column("token",String(64),unique=True,nullable=False),
    Column("email",String(254)), Column("version",Integer,nullable=False),
    Column("stage",String(32),nullable=False),Column("location",String(100),nullable=False),
    Column("strategy",String(80),nullable=False),Column("due",String(40),nullable=False),
    Column("promised_at",String(40)), Column("promise_source",String(32)))
notices = Table("order_notices", Base.metadata,
    Column("id",String(36),primary_key=True),
    Column("event_id",String(80),nullable=False,index=True),
    Column("at",String(40),nullable=False,index=True),Column("message",Text,nullable=False),
    Column("stage",String(32),nullable=False),Column("location",String(100),nullable=False),
    Column("strategy",String(80),nullable=False),Column("due",String(40),nullable=False),
    Column("state",String(24),nullable=False),
    Column("mail_claim_token", String(64)),
    Column("mail_claim_expires_at", String(40)),
    Column("mail_attempt", Integer),
    Column("mail_next_attempt_at", String(40)),
    Column("mail_recipient_hash", String(64)),
    Column("mail_provider_id", String(128)),
    Column("mail_resolution", Text))

source_movements = Table("source_movements", Base.metadata,
        Column("source", String(40), primary_key=True),
        Column("external_id", String(120), primary_key=True),
        Column("event_id", String(80), nullable=False, index=True),
        Column("occurred_at", String(40), nullable=False),
        Column("payload_hash", String(64), nullable=False),
        Column("payload", Text, nullable=False),
        Column("tracking_version", Integer, nullable=False))

customer_support = Table("customer_support", Base.metadata,
    Column("ticket_id", String(36), primary_key=True),
    Column("event_id", String(80), nullable=False, index=True),
    Column("dedupe_key", String(64), nullable=False, unique=True),
    Column("message", Text, nullable=False),
    Column("status", String(16), nullable=False),
    Column("created_at", String(40), nullable=False))

customer_accounts = Table("customer_accounts", Base.metadata,
    Column("customer_id", String(36), primary_key=True),
    Column("login", String(120), unique=True, nullable=False),
    Column("password_hash", String(180), nullable=False))
customer_orders = Table("customer_orders", Base.metadata,
    Column("event_id", String(80), primary_key=True),
    Column("customer_id", ForeignKey("customer_accounts.customer_id"), nullable=False, index=True))
customer_sessions = Table("customer_sessions", Base.metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("customer_id", ForeignKey("customer_accounts.customer_id"), nullable=False, index=True),
    Column("expires_at", String(40), nullable=False))
