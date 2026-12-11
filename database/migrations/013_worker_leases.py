"""Add expiring cursor ownership without changing shipment records."""
from sqlalchemy import Column, DateTime, MetaData, String, Table
from app.migrate import create_tables

metadata = MetaData()
leases = Table("worker_leases", metadata, Column("resource", String(160), primary_key=True),
               Column("owner", String(36), nullable=False),
               Column("expires_at", DateTime(timezone=True), nullable=False))


def upgrade(conn):
    create_tables(conn, leases)
