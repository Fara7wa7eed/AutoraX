"""007: persisted evidence-grounded Digital Twin recommendations and human decisions."""
from sqlalchemy import (JSON, CheckConstraint, Column, DateTime, Index, MetaData, String, Table, Text)
from sqlalchemy.dialects.postgresql import JSONB

from app.migrate import create_tables

JSONType = JSON().with_variant(JSONB(), "postgresql")
metadata = MetaData()
Table(
    "disruption_recommendations", metadata,
    Column("recommendation_id", String(36), primary_key=True),
    Column("scenario_id", String(64), nullable=False, index=True),
    Column("scenario_run_ids", JSONType, nullable=False),
    Column("payload", JSONType, nullable=False),
    Column("status", String(24), nullable=False),
    Column("reviewer", String(120)),
    Column("review_reason", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("reviewed_at", DateTime(timezone=True)),
    CheckConstraint("status IN ('pending_review', 'approved', 'rejected')", name="ck_disruption_recommendation_status"),
    Index("ix_disruption_recommendations_status_created", "status", "created_at"),
)


def upgrade(conn):
    create_tables(conn, metadata.tables["disruption_recommendations"])
