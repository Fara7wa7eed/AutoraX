"""Keep sandbox dispatch failure and retry state independently of the business decision."""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, MetaData, String, Table
from app.migrate import create_tables

metadata=MetaData()
Table("recovery_handoffs",metadata,Column("intervention_id",String(36),primary_key=True))
failures=Table("fulfillment_failures",metadata,
    Column("intervention_id",ForeignKey("recovery_handoffs.intervention_id"),primary_key=True),
    Column("attempts",Integer,nullable=False),Column("last_attempt_id",String(36),nullable=False),
    Column("kind",String(32),nullable=False),Column("next_retry",DateTime(timezone=True)),
    Column("updated_at",DateTime(timezone=True),nullable=False))


attempts=Table("fulfillment_attempts",metadata,
    Column("intervention_id",ForeignKey("recovery_handoffs.intervention_id"),primary_key=True),
    Column("attempt_id",String(36),primary_key=True),Column("attempt_number",Integer,nullable=False))

def upgrade(conn):
    create_tables(conn,failures,attempts)
