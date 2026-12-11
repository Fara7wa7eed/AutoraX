from sqlalchemy import Column, Integer, MetaData, String, Table, Text
from app.migrate import create_tables

metadata = MetaData()
tracking = Table("order_tracking", metadata,
    Column("event_id",String(80),primary_key=True),
    Column("reference",String(120),nullable=False),
    Column("token",String(64),unique=True,nullable=False),
    Column("email",String(254)), Column("version",Integer,nullable=False),
    Column("stage",String(32),nullable=False),Column("location",String(100),nullable=False),
    Column("strategy",String(80),nullable=False),Column("due",String(40),nullable=False))
notices = Table("order_notices", metadata,
    Column("id",String(36),primary_key=True),
    Column("event_id",String(80),nullable=False,index=True),
    Column("at",String(40),nullable=False,index=True),Column("message",Text,nullable=False),
    Column("stage",String(32),nullable=False),Column("location",String(100),nullable=False),
    Column("strategy",String(80),nullable=False),Column("due",String(40),nullable=False),
    Column("state",String(24),nullable=False))


def upgrade(conn):
    create_tables(conn,tracking,notices)
