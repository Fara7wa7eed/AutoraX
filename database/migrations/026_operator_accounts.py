"""Named operators and their current revocable workspace session."""
from sqlalchemy import Column, MetaData, String, Table

from app.migrate import create_tables

metadata = MetaData()
operators = Table("operator_accounts", metadata,
    Column("login", String(120), primary_key=True),
    Column("password_hash", String(180), nullable=False),
    Column("session_hash", String(64), unique=True),
    Column("expires_at", String(40)),
)


def upgrade(conn):
    create_tables(conn, operators)
    if conn.dialect.name == "postgresql":
        conn.exec_driver_sql("ALTER TABLE operator_accounts ENABLE ROW LEVEL SECURITY")
