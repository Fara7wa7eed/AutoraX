"""Named customers, exclusive tracked-order ownership, and revocable sessions."""
from sqlalchemy import Column, ForeignKey, MetaData, String, Table
from app.migrate import create_tables

metadata = MetaData()
accounts = Table("customer_accounts", metadata,
    Column("customer_id", String(36), primary_key=True),
    Column("login", String(120), unique=True, nullable=False),
    Column("password_hash", String(180), nullable=False))
ownership = Table("customer_orders", metadata,
    Column("event_id", String(80), primary_key=True),
    Column("customer_id", ForeignKey("customer_accounts.customer_id"), nullable=False, index=True))
sessions = Table("customer_sessions", metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("customer_id", ForeignKey("customer_accounts.customer_id"), nullable=False, index=True),
    Column("expires_at", String(40), nullable=False))


def upgrade(conn):
    create_tables(conn,accounts,ownership,sessions)
