"""Keep the trial snapshot and backend dispatch reservations across restarts."""
from sqlalchemy import Column, Integer, MetaData, String, Table

from app.migrate import create_tables

metadata = MetaData()
budget = Table("automation_trial_budget", metadata,
    Column("id", Integer, primary_key=True),
    Column("expires_at", String(40), nullable=False),
    Column("operations", Integer, nullable=False),
    Column("testing", Integer, nullable=False),
    Column("emergency", Integer, nullable=False),
    Column("scheduled_remaining", Integer, nullable=False),
    Column("reserved", Integer, nullable=False),
)


def upgrade(conn):
    create_tables(conn, budget)
