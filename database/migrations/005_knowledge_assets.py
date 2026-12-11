"""005: metadata and processing records for the managed supply-chain knowledge library."""
from sqlalchemy import (JSON, Boolean, Column, DateTime, MetaData, String, Table, Text, inspect, text)
from sqlalchemy.dialects.postgresql import JSONB

from app.migrate import create_tables

JSONType = JSON().with_variant(JSONB(), "postgresql")
metadata = MetaData()
Table(
    "knowledge_assets", metadata,
    Column("doc_id", String(80), primary_key=True),
    Column("document_name", String(255), nullable=False),
    Column("document_type", String(16), nullable=False),
    Column("category", String(64), nullable=False),
    Column("version", String(32), nullable=False),
    Column("source", String(255), nullable=False),
    Column("sha256", String(64), nullable=False, index=True),
    Column("path", Text, nullable=False),
    Column("provenance", String(64), nullable=False),
    Column("processing_status", String(24), nullable=False),
    Column("error", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("last_modified", DateTime(timezone=True), nullable=False),
)


def upgrade(conn):
    columns = {c["name"] for c in inspect(conn).get_columns("documents")}
    if "metadata_json" not in columns:
        conn.execute(text("ALTER TABLE documents ADD COLUMN metadata_json JSON NOT NULL DEFAULT '{}'"))
    if "active" not in columns:
        conn.execute(text("ALTER TABLE documents ADD COLUMN active BOOLEAN NOT NULL DEFAULT TRUE"))
    create_tables(conn, metadata.tables["knowledge_assets"])
