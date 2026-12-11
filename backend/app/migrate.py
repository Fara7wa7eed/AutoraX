"""Versioned schema migrations: database/migrations/NNN_name.py, applied in order on every startup.

A migration defines upgrade(conn) with SQLAlchemy Core, so one file serves SQLite and PostgreSQL, and declares
its tables in a module-level `metadata`. Applied versions are recorded in schema_migrations. All pending
migrations run in one transaction: if one fails, the database is left as it was.

A database built by the old Base.metadata.create_all (tables but no schema_migrations) is baselined in place:
001 creates only what is missing, checks the tables that exist, and is recorded with baseline = true. Rows are kept.

CLI, from backend/:  python -m app.migrate status|upgrade
"""
import argparse
import importlib.util
import logging
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import (Boolean, Column, DateTime, MetaData, String, Table, UniqueConstraint, insert, inspect, select,
                        text)
from sqlalchemy.engine import Connection, Engine

from .config import settings
from .db import engine as app_engine

log = logging.getLogger("autorax.migrate")

FILE_NAME = re.compile(r"^(\d{3})_(\w+)\.py$")
PG_LOCK_KEY = 4417201  # any constant; every runner takes this advisory lock

schema_migrations = Table(
    "schema_migrations", MetaData(),
    Column("version", String(16), primary_key=True),
    Column("name", String(120), nullable=False),
    # True for 001 on a database built by the old create_all: its tables were checked and kept, not created.
    Column("baseline", Boolean, nullable=False),
    Column("applied_at", DateTime(timezone=True), nullable=False),
)


class MigrationError(RuntimeError):
    pass


class Migration(NamedTuple):
    version: str
    name: str
    path: Path

    def load(self):
        spec = importlib.util.spec_from_file_location(f"autorax_migration_{self.version}", self.path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def discover(folder: str | Path | None = None) -> list[Migration]:
    folder = Path(folder or settings.migrations_dir)
    if not folder.is_dir():
        raise MigrationError(f"migrations folder not found: {folder}")
    found: dict[str, Migration] = {}
    for path in sorted(folder.glob("*.py")):
        if m := FILE_NAME.match(path.name):
            if m[1] in found:
                raise MigrationError(f"two migrations numbered {m[1]}: {found[m[1]].path.name}, {path.name}")
            found[m[1]] = Migration(m[1], m[2], path)
    if not found:
        raise MigrationError(f"no NNN_name.py migrations in {folder}")
    return [found[v] for v in sorted(found)]


def create_tables(conn: Connection, *tables: Table) -> None:
    """For migration files: creates each table with its indexes (pass them in dependency order).

    A table that already exists (a database built by create_all) is checked instead: it must have the
    expected columns and unique constraints, and its missing indexes are added.
    """
    insp = inspect(conn)
    for table in tables:
        if not insp.has_table(table.name):
            table.create(conn)
            continue
        columns = {c["name"] for c in insp.get_columns(table.name)}
        uniques = {frozenset(u["column_names"]) for u in insp.get_unique_constraints(table.name)}
        uniques |= {frozenset(i["column_names"]) for i in insp.get_indexes(table.name) if i["unique"]}
        missing = [c.name for c in table.columns if c.name not in columns]
        missing += [f"UNIQUE ({', '.join(c.name for c in u.columns)})" for u in table.constraints
                    if isinstance(u, UniqueConstraint) and frozenset(c.name for c in u.columns) not in uniques]
        if missing:
            raise MigrationError(f"table {table.name} already exists without {', '.join(missing)}; it predates this "
                                 "schema. Back up the database, then rebuild it or migrate it by hand.")
        for index in table.indexes:
            index.create(conn, checkfirst=True)


def _begin(conn: Connection) -> None:
    """Opens the migration transaction and serializes runners (several workers can start at once)."""
    if conn.dialect.name == "sqlite":
        # pysqlite never BEGINs before DDL, so CREATE TABLE would autocommit; IMMEDIATE also takes the write lock.
        conn.exec_driver_sql("BEGIN IMMEDIATE")
    elif conn.dialect.name == "postgresql":
        conn.execute(text(f"SELECT pg_advisory_xact_lock({PG_LOCK_KEY})"))  # released at commit or rollback


def _built_by_create_all(tables: set[str]) -> bool:
    return "events" in tables and schema_migrations.name not in tables


def upgrade(engine: Engine, folder: str | Path | None = None) -> list[str]:
    """Applies pending migrations in order, in one transaction. Returns the versions applied ([] = up to date)."""
    migrations = discover(folder)
    with engine.connect() as conn:
        _begin(conn)
        baseline = _built_by_create_all(set(inspect(conn).get_table_names()))
        schema_migrations.create(conn, checkfirst=True)
        done = set(conn.scalars(select(schema_migrations.c.version)))
        if unknown := done - {m.version for m in migrations}:
            raise MigrationError(f"database has migrations {sorted(unknown)} that this code does not have "
                                 "(it was upgraded by newer code); use matching code or a fresh database")
        applied = []
        for m in migrations:
            if m.version in done:
                continue
            m.load().upgrade(conn)
            conn.execute(insert(schema_migrations).values(
                version=m.version, name=m.name, baseline=baseline and m.version == "001",
                applied_at=datetime.now(timezone.utc)))
            applied.append(m.version)
        conn.commit()
    if applied:
        log.info("schema migrations applied: %s%s", ", ".join(applied),
                 " (001 baselined: the create_all tables were kept with their rows)" if baseline else "")
    else:
        log.info("schema up to date at %s", migrations[-1].version)
    return applied


def status(engine: Engine, folder: str | Path | None = None) -> list[dict]:
    """One row per migration file, plus any version only the database knows, with its state."""
    migrations = discover(folder)
    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
        rows = ({r.version: r for r in conn.execute(select(schema_migrations))}
                if schema_migrations.name in tables else {})
    out = []
    for m in migrations:
        r = rows.pop(m.version, None)
        if r is not None:
            state = "applied (baseline)" if r.baseline else "applied"
        else:
            state = "pending (will baseline)" if m.version == "001" and _built_by_create_all(tables) else "pending"
        out.append(dict(version=m.version, name=m.name, state=state, applied_at=r.applied_at if r else None))
    out += [dict(version=v, name=r.name, state="unknown to this code", applied_at=r.applied_at)
            for v, r in sorted(rows.items())]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.migrate", description="AutoraX schema migrations")
    ap.add_argument("command", choices=("status", "upgrade"))
    args = ap.parse_args(argv)
    try:
        if args.command == "upgrade":
            applied = upgrade(app_engine)
            print(f"applied: {', '.join(applied)}" if applied else "already up to date")
        print(f"database: {app_engine.url.render_as_string(hide_password=True)}")
        for r in status(app_engine):
            at = r["applied_at"]
            when = f"{(at.astimezone(timezone.utc) if at.tzinfo else at):%Y-%m-%d %H:%M:%S} UTC" if at else ""
            print(f"  {r['version']} {r['name']:<24} {r['state']:<24} {when}")
    except MigrationError as e:
        print(f"migration error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # Run through the package module: migration files import app.migrate and must share its MigrationError.
    from app.migrate import main as package_main

    sys.exit(package_main())
