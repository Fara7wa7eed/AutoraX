"""Durable customer support cases attached to a private tracked order."""
from sqlalchemy import Column, MetaData, String, Table, Text
from app.migrate import create_tables

metadata = MetaData()
tickets = Table("customer_support", metadata,
    Column("ticket_id", String(36), primary_key=True),
    Column("event_id", String(80), nullable=False, index=True),
    Column("dedupe_key", String(64), nullable=False, unique=True),
    Column("message", Text, nullable=False),
    Column("status", String(16), nullable=False),
    Column("created_at", String(40), nullable=False))


def upgrade(conn):
    create_tables(conn, tickets)
