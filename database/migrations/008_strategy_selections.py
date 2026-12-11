"""008: persisted planner selections tied to the simulation run set they compared."""
from sqlalchemy import (CheckConstraint, Column, DateTime, Index, JSON, MetaData, String, Table, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB

from app.migrate import create_tables

JSONType = JSON().with_variant(JSONB(), "postgresql")
metadata = MetaData()
Table(
    "strategy_selections", metadata,
    Column("selection_id", String(36), primary_key=True),
    Column("scenario_id", String(64), nullable=False),
    Column("strategy_id", String(32), nullable=False),
    Column("scenario_run_ids", JSONType, nullable=False),
    Column("status", String(24), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("scenario_id", name="uq_strategy_selections_scenario"),
    CheckConstraint("strategy_id IN ('STRAT-00', 'STRAT-01', 'STRAT-02', 'STRAT-03', 'STRAT-04', 'STRAT-05', 'STRAT-06')",
                    name="ck_strategy_selections_strategy"),
    CheckConstraint("status = 'selected'", name="ck_strategy_selections_status"),
    Index("ix_strategy_selections_updated", "updated_at"),
)


def upgrade(conn):
    create_tables(conn, metadata.tables["strategy_selections"])
