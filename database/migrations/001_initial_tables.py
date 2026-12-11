"""001: the eight tables backend/app/models.py defined before migrations existed.

A frozen copy of what Base.metadata.create_all produced, so a database built by create_all already is this
schema: the runner baselines it and keeps its rows. Never edit this file; change the schema with a new
migration plus the matching change in models.py.
"""
from sqlalchemy import (JSON, CheckConstraint, Column, DateTime, Float, ForeignKey, Index, Integer, MetaData, String,
                        Table, Text, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB

from app.migrate import create_tables

JSONType = JSON().with_variant(JSONB(), "postgresql")
TZ = DateTime(timezone=True)

metadata = MetaData()

Table(
    "events", metadata,
    Column("event_id", String(80), primary_key=True),
    Column("event_type", String(80), nullable=False),
    Column("source_dataset", String(80), nullable=False),
    Column("source_record_id", String(120), nullable=False),
    Column("event_time", TZ),
    Column("ingested_at", TZ, nullable=False),
    Column("data_class", String(32), nullable=False),
    Column("schema_version", String(16), nullable=False),
    Column("features", JSONType, nullable=False),
    Column("target_late_delivery", Integer),
    Column("payload_hash", String(64), nullable=False),
    Column("status", String(16), nullable=False),
    Column("status_reason", Text),
    Column("updated_at", TZ, nullable=False),
    UniqueConstraint("source_dataset", "source_record_id", name="uq_events_source"),
    CheckConstraint("data_class IN ('real_historical_benchmark', 'synthetic_test')", name="ck_events_data_class"),
    CheckConstraint("status IN ('pending', 'predicted', 'analyzed', 'failed', 'quarantined')", name="ck_events_status"),
    Index("ix_events_status_ingested", "status", "ingested_at"),
)

Table(
    "predictions", metadata,
    Column("prediction_id", String(36), primary_key=True),
    Column("event_id", String(80), ForeignKey("events.event_id"), nullable=False, index=True),
    Column("model_name", String(80)),
    Column("model_version", String(64), nullable=False),
    Column("feature_schema_version", String(32), nullable=False),
    Column("target_name", String(64), nullable=False),
    Column("predicted_class", Integer, nullable=False),
    Column("risk_score", Float, nullable=False),
    Column("threshold", Float),
    Column("score_interpretation", String(64), nullable=False),
    Column("warnings", JSONType, nullable=False),
    Column("created_at", TZ, nullable=False),
    UniqueConstraint("event_id", "model_version", name="uq_predictions_event_model"),
    CheckConstraint("risk_score >= 0 AND risk_score <= 1", name="ck_predictions_score"),
)

Table(
    "recommendations", metadata,
    Column("recommendation_id", String(36), primary_key=True),
    Column("event_id", String(80), ForeignKey("events.event_id"), nullable=False, index=True),
    Column("prediction_id", String(36), ForeignKey("predictions.prediction_id")),
    Column("idempotency_key", String(120), unique=True),
    Column("risk_summary", Text, nullable=False),
    Column("evidence_status", String(16), nullable=False),
    Column("payload", JSONType, nullable=False),
    Column("status", String(16), nullable=False),
    Column("created_at", TZ, nullable=False),
)

Table(
    "action_reviews", metadata,
    Column("review_id", String(36), primary_key=True),
    Column("recommendation_id", String(36), ForeignKey("recommendations.recommendation_id"), nullable=False,
           index=True),
    Column("reviewer", String(120), nullable=False),
    Column("decision", String(16), nullable=False),
    Column("reason", Text),
    Column("created_at", TZ, nullable=False),
)

Table(
    "workflow_executions", metadata,
    Column("execution_id", String(80), primary_key=True),
    Column("workflow", String(80), nullable=False),
    Column("workflow_version", String(32)),
    Column("event_id", String(80), ForeignKey("events.event_id"), index=True),
    Column("status", String(16), nullable=False),
    Column("stage", String(80)),
    Column("error_code", String(80)),
    Column("started_at", TZ, nullable=False),
    Column("finished_at", TZ),
)

Table(
    "alerts", metadata,
    Column("alert_id", String(36), primary_key=True),
    Column("event_id", String(80), ForeignKey("events.event_id"), nullable=False, index=True),
    Column("channel", String(32), nullable=False),
    Column("idempotency_key", String(120), nullable=False, unique=True),  # brief: alerts.idempotency_key UNIQUE
    Column("status", String(16), nullable=False),
    Column("sent_at", TZ, nullable=False),
)

Table(
    "replay_cursors", metadata,
    Column("name", String(64), primary_key=True),
    Column("dataset_fingerprint", String(64), nullable=False),
    Column("position", Integer, nullable=False),
    Column("pending_batch_token", String(36)),
    Column("pending_end", Integer),
    Column("last_committed_token", String(36)),
    Column("updated_at", TZ, nullable=False),
)

Table(
    "documents", metadata,
    Column("chunk_id", String(160), primary_key=True),
    Column("doc_id", String(80), nullable=False, index=True),
    Column("doc_version", String(32), nullable=False),
    Column("block_id", String(32), nullable=False),
    Column("rule_id", String(16), index=True),
    Column("section", String(32), nullable=False),
    Column("title", String(200), nullable=False),
    Column("text", Text, nullable=False),
    Column("sha256", String(64), nullable=False),
    Column("embedding", JSONType),
    Column("embedding_model", String(80)),
    Column("indexed_at", TZ, nullable=False),
)


def upgrade(conn):
    create_tables(conn, *metadata.sorted_tables)
