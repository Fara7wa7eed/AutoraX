"""009: classify user-entered shipments independently from replay and simulation records."""
from sqlalchemy import (Column, DateTime, Integer, MetaData, String, Table, Text, CheckConstraint,
                        UniqueConstraint, Index, inspect, text)
from sqlalchemy.types import JSON
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()
JSONType = JSON().with_variant(JSONB(), "postgresql")


def upgrade(conn):
    if conn.dialect.name == "sqlite":
        # Rebuild only events. Keep its name stable so all existing foreign keys remain valid.
        conn.execute(text("PRAGMA defer_foreign_keys=ON"))
        old_columns = [c["name"] for c in inspect(conn).get_columns("events")]
        events_new = Table("events_new", metadata,
            Column("event_id", String(80), primary_key=True), Column("event_type", String(80), nullable=False),
            Column("source_dataset", String(80), nullable=False), Column("source_record_id", String(120), nullable=False),
            Column("event_time", DateTime(timezone=True)), Column("ingested_at", DateTime(timezone=True), nullable=False),
            Column("data_class", String(32), nullable=False), Column("schema_version", String(16), nullable=False),
            Column("features", JSONType, nullable=False), Column("target_late_delivery", Integer),
            Column("payload_hash", String(64), nullable=False), Column("status", String(16), nullable=False),
            Column("status_reason", Text), Column("updated_at", DateTime(timezone=True), nullable=False),
            UniqueConstraint("source_dataset", "source_record_id", name="uq_events_source"),
            CheckConstraint("data_class IN ('real_historical_benchmark', 'synthetic_test', 'operational_input')", name="ck_events_data_class"),
            CheckConstraint("status IN ('pending', 'predicted', 'analyzed', 'failed', 'quarantined')", name="ck_events_status"))
        # A database bootstrapped with the current ORM can already have the later metadata column.
        if "order_metadata" in old_columns:
            events_new.append_column(Column("order_metadata", JSONType))
        events_new.create(conn)
        cols = ", ".join(old_columns)
        conn.execute(text(f"INSERT INTO events_new ({cols}) SELECT {cols} FROM events"))
        conn.execute(text("DROP TABLE events"))
        conn.execute(text("ALTER TABLE events_new RENAME TO events"))
        conn.execute(text("CREATE INDEX ix_events_status_ingested ON events (status, ingested_at)"))
        conn.execute(text("CREATE INDEX ix_events_ingested_at ON events (ingested_at)"))
    else:
        conn.execute(text("ALTER TABLE events DROP CONSTRAINT ck_events_data_class"))
        conn.execute(text("ALTER TABLE events ADD CONSTRAINT ck_events_data_class CHECK (data_class IN ('real_historical_benchmark', 'synthetic_test', 'operational_input'))"))
