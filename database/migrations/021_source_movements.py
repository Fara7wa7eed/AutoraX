"""Append-only records accepted by the operational checkpoint adapter."""
from sqlalchemy import Column, Integer, MetaData, String, Table, Text
from app.migrate import create_tables

metadata = MetaData()


def define(metadata):
    return Table("source_movements", metadata,
        Column("source", String(40), primary_key=True),
        Column("external_id", String(120), primary_key=True),
        Column("event_id", String(80), nullable=False, index=True),
        Column("occurred_at", String(40), nullable=False),
        Column("payload_hash", String(64), nullable=False),
        Column("payload", Text, nullable=False),
        Column("tracking_version", Integer, nullable=False))


movements = define(metadata)


def upgrade(conn):
    create_tables(conn, movements)
