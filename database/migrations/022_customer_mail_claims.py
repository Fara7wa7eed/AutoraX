"""Capture mail reservation and provider acceptance data alongside tracking notices."""
from sqlalchemy import MetaData, inspect, text

metadata = MetaData()

COLUMNS = {
    "mail_claim_token": "VARCHAR(64)",
    "mail_claim_expires_at": "VARCHAR(40)",
    "mail_attempt": "INTEGER",
    "mail_next_attempt_at": "VARCHAR(40)",
    "mail_recipient_hash": "VARCHAR(64)",
    "mail_provider_id": "VARCHAR(128)",
    "mail_resolution": "TEXT",
}


def upgrade(conn):
    existing = {column["name"] for column in inspect(conn).get_columns("order_notices")}
    for name, sql_type in COLUMNS.items():
        if name not in existing:
            conn.execute(text(f"ALTER TABLE order_notices ADD COLUMN {name} {sql_type}"))
