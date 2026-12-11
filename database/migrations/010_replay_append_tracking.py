"""010: remember source length to accept append-only order feed growth."""
from sqlalchemy import Column, Integer, MetaData, String, Table, text, inspect

metadata = MetaData()
Table("replay_cursors", metadata,
    Column("name", String(64), primary_key=True), Column("dataset_fingerprint", String(64), nullable=False),
    Column("dataset_size", Integer), Column("position", Integer, nullable=False),
    Column("pending_batch_token", String(36)), Column("pending_end", Integer),
    Column("last_committed_token", String(36)), Column("updated_at", __import__("sqlalchemy").DateTime(timezone=True), nullable=False))

def upgrade(conn):
    columns = {c["name"] for c in inspect(conn).get_columns("replay_cursors")}
    if "dataset_size" not in columns:
        conn.execute(text("ALTER TABLE replay_cursors ADD COLUMN dataset_size INTEGER"))
