"""Reviewer eligibility and availability. Existing reviewers start with planner permissions."""
from sqlalchemy import Boolean, Column, ForeignKey, MetaData, String, Table
from app.migrate import create_tables

metadata = MetaData()
Table("recovery_reviewers", metadata, Column("reviewer_id", String(120), primary_key=True))
profiles = Table("reviewer_profiles",metadata,
    Column("reviewer_id",ForeignKey("recovery_reviewers.reviewer_id"),primary_key=True),
    Column("role",String(32),nullable=False),Column("available",Boolean,nullable=False))


def upgrade(conn):
    create_tables(conn,profiles)
