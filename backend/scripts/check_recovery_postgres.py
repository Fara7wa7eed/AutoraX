"""Run from backend with a disposable PostgreSQL URL in AUTORAX_TEST_POSTGRES_URL."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import create_engine, text, update
from sqlalchemy.orm import sessionmaker

from app import leases, migrate, recovery
from app.errors import ApiError
from app.models import Event, Recommendation, WorkerLease
from app.schemas import ReviewIn


def verify(db_factory):
    key = str(uuid4())

    def contend(_):
        with db_factory() as db:
            try:
                return leases.claim(db, key)
            except ApiError as error:
                assert error.code == "batch_in_progress"

    with ThreadPoolExecutor(max_workers=6) as pool:
        winners = [owner for owner in pool.map(contend, range(6)) if owner]
    assert len(winners) == 1
    with db_factory() as db:
        db.execute(update(WorkerLease).where(WorkerLease.resource == key)
                   .values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        db.commit()
        next_owner = leases.claim(db, key)
        leases.release(db, key, winners[0])
        leases.renew(db, key, next_owner)
        db.commit()
        leases.release(db, key, next_owner)

        actor = recovery.enroll(recovery.ReviewerIn(reviewer_id=key, region=key), db)
        event = Event(event_id=key, event_type="order", schema_version="v1", source_dataset="test",
                      source_record_id=key, data_class="operational_input", features={"order_region": key},
                      payload_hash=key)
        db.add(event)
        db.flush()
        rec = Recommendation(event_id=key, risk_summary="Test shipment", evidence_status="partial",
                             payload={"recommended_actions": [{"action": "PRIORITISE"}]})
        db.add(rec)
        db.flush()
        recovery.open_case(db, rec, event)
        db.commit()
        review = ReviewIn(decision="approved", reviewer="client-provided-name")
        assert recovery.decide(db, rec, review, actor["token"]) == key
        db.commit()
        iid = recovery.detail(rec.recommendation_id, db)["handoff"]["intervention_id"]
        receipt = recovery.acknowledge(iid, db)
        assert recovery.acknowledge(iid, db) == receipt
        outcome = recovery.OutcomeIn(result="successful", evidence="Test carrier receipt")
        assert recovery.sandbox_outcome(iid, outcome, db)["evidence_class"] == "simulated"
        case = recovery.detail(rec.recommendation_id, db)
        assert case["state"] == "closed"
        assert sum(e["action"] == "sandbox_acknowledged" for e in case["timeline"]) == 1


if __name__ == "__main__":
    url = os.environ["AUTORAX_TEST_POSTGRES_URL"]
    admin = create_engine(url)
    schema = "autorax_test_" + uuid4().hex
    with admin.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        assert migrate.upgrade(engine) == [m.version for m in migrate.discover()]
        assert migrate.upgrade(engine) == []
        verify(sessionmaker(bind=engine, expire_on_commit=False))
        print("PASS PostgreSQL migrations, contention, stale release, review, receipt replay and closure")
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()
