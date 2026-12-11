from sqlalchemy import Column, Integer, MetaData, String, Table, Text
from app.migrate import create_tables

metadata = MetaData()
command = Table("incident_command", metadata,
    Column("intervention_id", String(36), primary_key=True),
    Column("owner", String(120), nullable=False),
    Column("status", String(16), nullable=False),
    Column("version", Integer, nullable=False),
    Column("history", Text, nullable=False))


def upgrade(conn):
    create_tables(conn, command)
