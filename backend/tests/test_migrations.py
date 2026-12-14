"""Versioned migrations (database/migrations, app/migrate.py): fresh database, idempotent re-run, baseline of a
database built by the old create_all, no drift from models.py, and app startup through the migrations."""
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, inspect, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app import migrate
from app.db import Base, engine, make_engine
from app.main import app

BACKEND = Path(__file__).resolve().parents[1]
VERSIONS = ["001", "002", "003", "004", "005", "006", "007", "008", "009", "010", "011", "012", "013", "014", "015", "016", "017", "018", "019", "020", "021", "022", "023", "024", "025", "026", "027"]
NOW = datetime(2026, 10, 26, tzinfo=timezone.utc)


@pytest.fixture()
def new_engine(tmp_path):
    made = []

    def make(name="m.db"):
        made.append(make_engine(f"sqlite:///{(tmp_path / name).as_posix()}"))
        return made[-1]

    yield make
    for e in made:
        e.dispose()


def _schema(eng) -> dict:
    """Everything the drift check compares. schema_migrations is the runner's own table, not a model."""
    insp = inspect(eng)
    return {t: dict(
        columns=sorted((c["name"], str(c["type"]), c["nullable"], c["default"]) for c in insp.get_columns(t)),
        pk=insp.get_pk_constraint(t)["constrained_columns"],
        fks=sorted((f["constrained_columns"], f["referred_table"], f["referred_columns"])
                   for f in insp.get_foreign_keys(t)),
        uniques=sorted((u["name"] or "", u["column_names"]) for u in insp.get_unique_constraints(t)),
        indexes=sorted((i["name"], i["column_names"], bool(i["unique"])) for i in insp.get_indexes(t)),
        checks=sorted((c["name"], c["sqltext"]) for c in insp.get_check_constraints(t)),
    ) for t in insp.get_table_names() if t != "schema_migrations"}


def _applied(eng) -> list[tuple]:
    sm = migrate.schema_migrations
    with eng.connect() as conn:
        return conn.execute(select(sm.c.version, sm.c.baseline, sm.c.applied_at).order_by(sm.c.version)).all()


def _migration(version: str):
    return next(m for m in migrate.discover() if m.version == version).load()


def test_fresh_database_gets_every_table_and_index(new_engine):
    eng = new_engine()
    assert migrate.upgrade(eng) == VERSIONS
    insp = inspect(eng)
    assert set(insp.get_table_names()) == set(Base.metadata.tables) | {"schema_migrations"}
    assert {"outcomes", "scenario_runs"} <= set(insp.get_table_names())
    for table in Base.metadata.sorted_tables:
        assert {i.name for i in table.indexes} <= {i["name"] for i in insp.get_indexes(table.name)}, table.name
    assert ["idempotency_key"] in [u["column_names"] for u in insp.get_unique_constraints("alerts")]
    assert [(v, b) for v, b, _ in _applied(eng)] == [(v, False) for v in VERSIONS]


def test_migrations_build_exactly_the_models_schema(new_engine):
    migrated, orm = new_engine("migrated.db"), new_engine("orm.db")
    migrate.upgrade(migrated)
    Base.metadata.create_all(orm)
    assert _schema(migrated) == _schema(orm)


def test_second_run_is_a_no_op(new_engine):
    eng = new_engine()
    migrate.upgrade(eng)
    before = _schema(eng), _applied(eng)
    assert migrate.upgrade(eng) == []
    assert (_schema(eng), _applied(eng)) == before


@pytest.mark.parametrize("missing", [(), ("documents",)], ids=["current", "before-rag-documents"])
def test_create_all_database_is_upgraded_in_place(new_engine, missing):
    """001 is the frozen create_all schema: build a database with it, store rows, then run the migrations."""
    eng = new_engine()
    old = _migration("001").metadata
    old.create_all(eng, tables=[t for t in old.sorted_tables if t.name not in missing])
    events, alerts = old.tables["events"], old.tables["alerts"]
    with eng.begin() as conn:
        conn.execute(insert(events).values(
            event_id="dataco:row:000001", event_type="shipment_risk_check",
            source_dataset="DataCo_clean_ml_dataset.csv", source_record_id="row:000001", ingested_at=NOW,
            data_class="real_historical_benchmark", schema_version="1.0.0",
            features={"shipping_mode": "Standard Class"}, payload_hash="0" * 64, status="pending", updated_at=NOW))
        conn.execute(insert(alerts).values(alert_id="a1", event_id="dataco:row:000001", channel="telegram",
                                           idempotency_key="dataco:row:000001:wf1:v1", status="sent", sent_at=NOW))

    assert migrate.upgrade(eng) == VERSIONS
    assert [(v, b) for v, b, _ in _applied(eng)] == [("001", True)] + [(v, False) for v in VERSIONS[1:]]
    with eng.connect() as conn:
        assert conn.scalars(select(events.c.event_id)).all() == ["dataco:row:000001"]
        assert conn.scalars(select(alerts.c.idempotency_key)).all() == ["dataco:row:000001:wf1:v1"]
    orm = new_engine("orm.db")
    Base.metadata.create_all(orm)
    assert _schema(eng) == _schema(orm)


def test_table_from_an_older_schema_stops_the_upgrade_and_changes_nothing(new_engine):
    eng = new_engine()
    with eng.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE events (event_id VARCHAR(80) PRIMARY KEY)")
    with pytest.raises(migrate.MigrationError, match="table events already exists without event_type"):
        migrate.upgrade(eng)
    # One transaction: documents (created by 001 before it reached events) and schema_migrations are rolled back.
    assert inspect(eng).get_table_names() == ["events"]


def test_database_from_newer_code_is_refused(new_engine):
    eng = new_engine()
    migrate.upgrade(eng)
    with eng.begin() as conn:
        conn.execute(insert(migrate.schema_migrations).values(version="999", name="future", baseline=False,
                                                              applied_at=NOW))
    with pytest.raises(migrate.MigrationError, match="999"):
        migrate.upgrade(eng)


def test_concurrent_runners_apply_each_migration_once(new_engine):
    """Two workers starting together on one database: one applies everything, the other waits and finds nothing."""
    engines, results, gate = [new_engine(), new_engine()], [], threading.Barrier(2)

    def run(eng):
        gate.wait()
        results.append(migrate.upgrade(eng))

    threads = [threading.Thread(target=run, args=(e,)) for e in engines]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert sorted(results) == [[], VERSIONS]


def test_migrations_render_for_postgresql():
    """No PostgreSQL server here: every table and index must render with tz-aware timestamps and JSONB."""
    pg = postgresql.dialect()
    for m in migrate.discover():
        for table in m.load().metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=pg))
            ddl += "".join(str(CreateIndex(i).compile(dialect=pg)) for i in table.indexes)
            assert "WITHOUT TIME ZONE" not in ddl and not re.search(r"\bJSON\b", ddl), (m.name, ddl)


def test_app_startup_runs_migrations_not_create_all(monkeypatch):
    Base.metadata.drop_all(engine)
    migrate.schema_migrations.drop(engine, checkfirst=True)

    def refuse(*args, **kwargs):
        raise AssertionError("startup must build the schema with migrations, not create_all")

    monkeypatch.setattr(Base.metadata, "create_all", refuse)
    with TestClient(app) as c:
        assert c.get("/ready").status_code == 200
    assert [v for v, _, _ in _applied(engine)] == VERSIONS
    assert set(Base.metadata.tables) <= set(inspect(engine).get_table_names())


def test_cli_upgrade_then_status(tmp_path):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"}

    def run(command):
        return subprocess.run([sys.executable, "-m", "app.migrate", command], cwd=BACKEND, env=env,
                              capture_output=True, text=True, timeout=120)

    up, st = run("upgrade"), run("status")
    assert up.returncode == 0 and up.stdout.startswith("applied: " + ", ".join(VERSIONS)), up.stderr
    assert st.returncode == 0 and st.stdout.count(" applied ") == len(VERSIONS) and "pending" not in st.stdout, st.stderr

def test_delivery_commitment_backfills_earliest_recorded_promise(new_engine):
    from sqlalchemy import text

    eng = new_engine()
    with eng.begin() as conn:
        _migration("018").upgrade(conn)
        conn.execute(text("""INSERT INTO order_tracking
            (event_id, reference, token, version, stage, location, strategy, due)
            VALUES ('order', 'REF', 'test-token', 2, 'Shipping', 'Hub', 'Monitor', '2090-01-01T00:00:00+00:00')"""))
        conn.execute(text("""INSERT INTO order_notices
            (id, event_id, at, message, stage, location, strategy, due, state)
            VALUES ('first', 'order', '2020-01-01T00:00:00+00:00', 'First update', 'Factory',
                    'Hub', 'Monitor', '2020-01-02T00:00:00+00:00', 'preview')"""))
        _migration("019").upgrade(conn)
        assert conn.execute(text("SELECT promised_at, due FROM order_tracking")).one() == (
            "2020-01-02T00:00:00+00:00", "2090-01-01T00:00:00+00:00")
