"""003: indexes for listing by status and time (brief section 6: indexes on event/status/time).

Lookups by event_id were indexed in 001, and the brief's alerts.idempotency_key UNIQUE is also in 001.
"""
from sqlalchemy import Column, DateTime, Index, MetaData, String, Table

TZ = DateTime(timezone=True)

metadata = MetaData()
# Tables created by 001; only the indexed columns are declared.
events = Table("events", metadata, Column("ingested_at", TZ))
recommendations = Table("recommendations", metadata, Column("status", String(16)), Column("created_at", TZ))
workflow_executions = Table("workflow_executions", metadata, Column("started_at", TZ))
alerts = Table("alerts", metadata, Column("sent_at", TZ))

INDEXES = (
    Index("ix_events_ingested_at", events.c.ingested_at),  # GET /v1/events without a status filter, newest first
    Index("ix_recommendations_status_created", recommendations.c.status,
          recommendations.c.created_at),  # review queue: pending_review, oldest first
    Index("ix_workflow_executions_started_at", workflow_executions.c.started_at),  # GET /v1/workflows, newest first
    Index("ix_alerts_sent_at", alerts.c.sent_at),  # alerts per day (LD-4 limit, monitoring)
)


def upgrade(conn):
    for index in INDEXES:
        index.create(conn, checkfirst=True)
