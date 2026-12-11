"""Record where the preserved commitment came from."""
from sqlalchemy import MetaData, inspect, text

metadata = MetaData()


def upgrade(conn):
    columns = {column["name"] for column in inspect(conn).get_columns("order_tracking")}
    if "promise_source" not in columns:
        conn.execute(text("ALTER TABLE order_tracking ADD COLUMN promise_source VARCHAR(32)"))
    conn.execute(text("""
        UPDATE order_tracking
        SET promise_source = CASE WHEN EXISTS (
            SELECT 1 FROM order_notices WHERE order_notices.event_id = order_tracking.event_id
        ) THEN 'earliest_notice' ELSE 'stored_estimate' END
        WHERE promise_source IS NULL
    """))
