from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import update
from app import leases
from app.db import SessionLocal
from app.errors import ApiError
from app.models import WorkerLease


def test_batch_requires_authentication(client):
    assert client.post("/v1/pipeline/run-batch").status_code == 401


def test_concurrent_claim_expiry_and_stale_owner(client):
    def contend(_):
        with SessionLocal() as db:
            try:
                return leases.claim(db, "case-a")
            except ApiError as exc:
                assert exc.status == 409
                return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        owners = [token for token in pool.map(contend, range(4)) if token]
    assert len(owners) == 1
    with SessionLocal() as db:
        db.execute(update(WorkerLease).values(expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
        db.commit()
        new = leases.claim(db, "case-a")
        with pytest.raises(ApiError, match="lease_lost"):
            leases.renew(db, "case-a", owners[0])
        leases.release(db, "case-a", owners[0])
        assert db.get(WorkerLease, "case-a").owner == new
