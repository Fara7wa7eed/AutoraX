from sqlalchemy import Column, MetaData, String, Table
from app.migrate import create_tables

metadata = MetaData()
Table("recommendations", metadata, Column("recommendation_id", String(36), primary_key=True))
from sqlalchemy import Column, DateTime, ForeignKey, String, Table, Text


def define(metadata):
    reviewers = Table("recovery_reviewers", metadata,
        Column("reviewer_id", String(120), primary_key=True),
        Column("token_hash", String(64), unique=True, nullable=False),
        Column("region", String(120), nullable=False))
    cases = Table("recovery_cases", metadata,
        Column("recommendation_id", ForeignKey("recommendations.recommendation_id"), primary_key=True),
        Column("reviewer_id", ForeignKey("recovery_reviewers.reviewer_id")),
        Column("deadline", DateTime(timezone=True), nullable=False),
        Column("state", String(32), nullable=False))
    handoffs = Table("recovery_handoffs", metadata,
        Column("intervention_id", String(36), primary_key=True),
        Column("recommendation_id", ForeignKey("recovery_cases.recommendation_id"), nullable=False, unique=True),
        Column("approved_action", Text, nullable=False),
        Column("state", String(32), nullable=False),
        Column("receipt", String(80)), Column("outcome", String(32)),
        Column("evidence", Text))
    history = Table("recovery_history", metadata,
        Column("entry_id", String(36), primary_key=True),
        Column("recommendation_id", ForeignKey("recovery_cases.recommendation_id"), nullable=False,index=True),
        Column("at", DateTime(timezone=True), nullable=False),
        Column("action", String(80), nullable=False), Column("actor", String(120), nullable=False))
    return reviewers, cases, handoffs, history

tables = define(metadata)


def upgrade(conn):
    create_tables(conn, *tables)
