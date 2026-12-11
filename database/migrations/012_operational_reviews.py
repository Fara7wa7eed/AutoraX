"""Store latest synchronized reviews and optional non-model order metadata."""
from sqlalchemy import Column, DateTime, ForeignKey, JSON, MetaData, String, Table, inspect, text
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()
JSONType = JSON().with_variant(JSONB(), "postgresql")
Table("events", metadata, Column("event_id", String(80), primary_key=True))
operational_reviews = Table(
    "operational_reviews", metadata,
    Column("event_id", String(80), ForeignKey("events.event_id"), primary_key=True),
    Column("review_id", String(36), nullable=False),
    Column("record", JSONType, nullable=False),
    Column("synced_at", DateTime(timezone=True), nullable=False),
)


def upgrade(conn):
    if not any(column["name"] == "order_metadata" for column in inspect(conn).get_columns("events")):
        column_type = JSONType.compile(dialect=conn.dialect)
        conn.execute(text(f"ALTER TABLE events ADD COLUMN order_metadata {column_type}"))
    operational_reviews.create(conn, checkfirst=True)
