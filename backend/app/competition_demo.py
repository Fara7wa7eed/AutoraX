"""Isolated synthetic records for the public competition deployment."""
import csv
import secrets
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from sqlalchemy import insert, select, text

from .models import Event, Prediction, customer_accounts, customer_orders, notices, tracking
from .predictor import get_predictor
from .replay import CASTS
from .schemas import EVENT_CONTRACT_VERSION, FEATURE_SCHEMA_VERSION, FeaturesV1


CUSTOMER_ID = "competition-customer"


def seed(db):
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(4417202)"))
    now = datetime.now(timezone.utc)
    if db.get(Event, "demo:001") is None:
        _seed_original_orders(db, now)
    _seed_dataco_orders(db, now)
    db.commit()


def _seed_original_orders(db, now):
    db.execute(insert(customer_accounts).values(
        customer_id=CUSTOMER_ID, login="competition-demo", password_hash="0" * 32 + ":invalid"))
    model = get_predictor()
    for index, stage, location, days, score in [
        (1, "Shipping", "Demo North Hub", -1, 0.91),
        (2, "Factory", "Demo Assembly Center", 3, 0.32),
        (3, "Delivered", "Demo South Market", 0, 0.12),
        (4, "Storage in", "Demo Central Warehouse", 2, 0.64),
    ]:
        event_id, reference = f"demo:{index:03}", f"DEMO-{index:03}"
        deadline = (now + timedelta(days=days)).isoformat()
        db.add(Event(event_id=event_id, source_dataset="competition_demo", source_record_id=reference,
                     event_type="shipment_risk_check", event_time=now, data_class="synthetic_test",
                     schema_version=EVENT_CONTRACT_VERSION, payload_hash=sha256(event_id.encode()).hexdigest(),
                     status="predicted", features={"shipping_mode": "Standard Class", "market": "Demo market",
                                                  "order_region": "Demo region", "category_name": "Demo supplies"},
                     order_metadata={"order_name": reference, "supplier_id": "demo-supplier"}))
        db.flush()
        db.add(Prediction(event_id=event_id, model_version=model.meta["model_version"],
                          model_name="Synthetic demo fixture", feature_schema_version=FEATURE_SCHEMA_VERSION,
                          predicted_class=int(score >= 0.5), risk_score=score, score_interpretation="Synthetic demo score"))
        db.execute(insert(tracking).values(event_id=event_id, reference=reference,
                                          token=secrets.token_hex(32), version=1, stage=stage, location=location,
                                          due=deadline, promised_at=deadline, promise_source="operator", strategy="Monitor"))
        db.execute(insert(notices).values(id=str(uuid4()), event_id=event_id, at=now.isoformat(),
                                         message=f"Demo checkpoint recorded at {location}.", stage=stage,
                                         location=location, due=deadline, strategy="Monitor", state="board only"))
        if index < 4:
            db.execute(insert(customer_orders).values(event_id=event_id, customer_id=CUSTOMER_ID))



def _seed_dataco_orders(db, now):
    dataset = "competition_dataco"
    existing = set(db.scalars(select(Event.source_record_id).where(Event.source_dataset == dataset)))
    fixture = Path(__file__).resolve().parents[2] / "data" / "samples" / "competition_dataco.csv"
    with fixture.open(encoding="utf-8", newline="") as handle:
        for index, row in enumerate(csv.DictReader(handle)):
            source_row = int(row.pop("cleaned_source_row"))
            reference = f"DEMO-DC-{source_row:06d}"
            if reference in existing:
                continue
            features = {name: CASTS[name](value) for name, value in row.items()}
            # Derive demo customer geography from order geography. The sample excludes customer locations.
            features.update(customer_country=features["order_country"], customer_state=features["order_state"])
            features = FeaturesV1.model_validate(features).model_dump()
            model = get_predictor()
            result = model.predict(features)
            event_id = f"demo:dataco:{source_row:06d}"
            stage, location, hours = (
                ("Shipping", "Demo North Hub", -24),
                ("Storage in", "Demo Central Warehouse", 1),
                ("Factory", "Demo Assembly Center", 72),
                ("Delivered", "Demo South Market", -12),
            )[index % 4]
            deadline = (now + timedelta(hours=hours)).isoformat()
            db.add(Event(event_id=event_id, source_dataset=dataset, source_record_id=reference,
                         event_type="shipment_risk_check", event_time=now, data_class="synthetic_test",
                         schema_version=EVENT_CONTRACT_VERSION, payload_hash=sha256(event_id.encode()).hexdigest(),
                         status="predicted", features=features,
                         order_metadata={"order_name": reference, "supplier_id": "demo-supplier"}))
            db.flush()
            db.add(Prediction(event_id=event_id, model_version=model.meta["model_version"],
                              model_name="DataCo demo scoring", feature_schema_version=FEATURE_SCHEMA_VERSION,
                              predicted_class=result["predicted_class"], risk_score=result["risk_score"],
                              warnings=result["warnings"]))
            db.execute(insert(tracking).values(event_id=event_id, reference=reference, token=secrets.token_hex(32),
                                              version=1, stage=stage, location=location, due=deadline,
                                              promised_at=deadline, promise_source="operator", strategy="Monitor"))
            db.execute(insert(notices).values(id=str(uuid4()), event_id=event_id, at=now.isoformat(),
                                             message=f"Demo checkpoint recorded at {location}.", stage=stage,
                                             location=location, due=deadline, strategy="Monitor", state="board only"))
