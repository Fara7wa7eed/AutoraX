"""011: durable per-order Telegram delivery, retry, and reminder state."""
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, Text, inspect, text

metadata = MetaData()
Table("alerts", metadata,
    Column("alert_id", String(36), primary_key=True),
    Column("event_id", String(80), nullable=False),
    Column("channel", String(32), nullable=False),
    Column("idempotency_key", String(120), nullable=False, unique=True),
    Column("status", String(16), nullable=False),
    Column("sent_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True)),
    Column("attempt_count", Integer, nullable=False, server_default="0"),
    Column("reminder_number", Integer, nullable=False, server_default="0"),
    Column("next_attempt_at", DateTime(timezone=True)),
    Column("last_attempt_at", DateTime(timezone=True)),
    Column("claim_token", String(36)),
    Column("lease_expires_at", DateTime(timezone=True)),
    Column("last_error", Text),
    Column("provider_message_id", String(80)),
)


def upgrade(conn):
    columns = {column["name"] for column in inspect(conn).get_columns("alerts")}
    additions = (
        Column("created_at", DateTime(timezone=True)),
        Column("attempt_count", Integer, nullable=False, server_default="0"),
        Column("reminder_number", Integer, nullable=False, server_default="0"),
        Column("next_attempt_at", DateTime(timezone=True)),
        Column("last_attempt_at", DateTime(timezone=True)),
        Column("claim_token", String(36)),
        Column("lease_expires_at", DateTime(timezone=True)),
        Column("last_error", Text),
        Column("provider_message_id", String(80)),
    )
    for column in additions:
        if column.name not in columns:
            type_sql = column.type.compile(dialect=conn.dialect)
            conn.execute(text(f"ALTER TABLE alerts ADD COLUMN {column.name} {type_sql}"
                              + (" NOT NULL DEFAULT 0" if column.name in {"attempt_count", "reminder_number"} else "")))
    conn.execute(text("UPDATE alerts SET created_at = sent_at WHERE created_at IS NULL"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_alerts_created_at ON alerts (created_at)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_alerts_next_attempt_at ON alerts (next_attempt_at)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_alerts_lease_expires_at ON alerts (lease_expires_at)"))
