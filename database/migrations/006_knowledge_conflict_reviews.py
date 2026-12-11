"""006: persisted human review for potential knowledge policy conflicts."""
from sqlalchemy import CheckConstraint, Column, DateTime, MetaData, String, Table, Text

from app.migrate import create_tables

metadata = MetaData()
Table(
    "knowledge_conflict_reviews", metadata,
    Column("conflict_id", String(64), primary_key=True),
    Column("doc_id_a", String(80), nullable=False),
    Column("doc_id_b", String(80), nullable=False),
    Column("decision", String(24), nullable=False),
    Column("reviewer", String(120), nullable=False),
    Column("reason", Text),
    Column("reviewed_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("decision IN ('confirmed_conflict', 'not_conflict')", name="ck_knowledge_conflict_decision"),
)


def upgrade(conn):
    create_tables(conn, metadata.tables["knowledge_conflict_reviews"])
