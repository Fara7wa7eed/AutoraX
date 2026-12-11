"""002: outcomes (policy LD-7 closure of a HIGH order) and scenario_runs (digital twin, Lane B).

outcomes.source = 'replay' marks an outcome derived from the historical benchmark label; it is never a real
result. scenario_runs hold simulation outputs: data_mode defaults to 'simulation' in the database itself.
More outcome columns (e.g. who closed it) come later as migration 004+.
"""
from sqlalchemy import (JSON, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, MetaData, String, Table,
                        Text)
from sqlalchemy.dialects.postgresql import JSONB

from app.migrate import create_tables

JSONType = JSON().with_variant(JSONB(), "postgresql")
TZ = DateTime(timezone=True)

metadata = MetaData()
# Created by 001; declared only so the foreign key below compiles.
Table("events", metadata, Column("event_id", String(80), primary_key=True))

outcomes = Table(
    "outcomes", metadata,
    Column("outcome_id", String(36), primary_key=True),
    Column("event_id", String(80), ForeignKey("events.event_id"), nullable=False, index=True),
    Column("outcome", String(32), nullable=False),
    Column("source", String(16), nullable=False),
    Column("closed_at", TZ, nullable=False),
    Column("notes", Text),
    Column("created_at", TZ, nullable=False),
    CheckConstraint("outcome IN ('delivered_on_time', 'delivered_late', 'cancelled', 'unresolved')",
                    name="ck_outcomes_outcome"),
    CheckConstraint("source IN ('replay', 'real')", name="ck_outcomes_source"),
)

scenario_runs = Table(
    "scenario_runs", metadata,
    Column("run_id", String(36), primary_key=True),
    Column("scenario_id", String(64), nullable=False),
    Column("strategy_id", String(32), nullable=False),
    Column("seed", Integer, nullable=False),
    Column("data_mode", String(32), nullable=False, server_default="simulation"),
    Column("source_dataset", String(120), nullable=False),
    Column("schema_version", String(16), nullable=False),
    Column("params", JSONType, nullable=False),
    Column("metrics", JSONType, nullable=False),
    Column("created_at", TZ, nullable=False),
    CheckConstraint("data_mode IN ('historical_replay', 'synthetic', 'simulation')",
                    name="ck_scenario_runs_data_mode"),
    Index("ix_scenario_runs_scenario_strategy", "scenario_id", "strategy_id"),
)


def upgrade(conn):
    create_tables(conn, outcomes, scenario_runs)
