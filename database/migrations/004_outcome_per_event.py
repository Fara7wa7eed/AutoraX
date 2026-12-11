"""004: one LD-7 outcome per event. The outcomes.event_id index from 002 becomes UNIQUE, so a retried or
concurrent POST /v1/outcomes cannot close the same order twice.
"""
from sqlalchemy import Column, Index, MetaData, String, Table, inspect

metadata = MetaData()
outcomes = Table("outcomes", metadata, Column("event_id", String(80)))
UNIQUE = Index("ix_outcomes_event_id", outcomes.c.event_id, unique=True)


def upgrade(conn):
    found = {i["name"]: i for i in inspect(conn).get_indexes("outcomes")}
    old = found.get(UNIQUE.name)
    if old is not None and old["unique"]:
        return  # database built by create_all from the current models
    if old is not None:
        Index(UNIQUE.name, outcomes.c.event_id).drop(conn)
    UNIQUE.create(conn)
