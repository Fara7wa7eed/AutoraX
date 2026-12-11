"""Preserve the first recorded delivery commitment when an estimate changes."""
from sqlalchemy import MetaData, inspect, text

metadata = MetaData()


def upgrade(conn):
    if "promised_at" not in {c["name"] for c in inspect(conn).get_columns("order_tracking")}:
        conn.execute(text("ALTER TABLE order_tracking ADD COLUMN promised_at VARCHAR(40)"))
    conn.execute(text("""
        UPDATE order_tracking
        SET promised_at = COALESCE((
            SELECT order_notices.due
            FROM order_notices
            WHERE order_notices.event_id = order_tracking.event_id
            ORDER BY order_notices.at, order_notices.id
            LIMIT 1
        ), due)
        WHERE promised_at IS NULL
    """))

