import os
import pathlib
import tempfile

import pytest

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]
LOCAL_TEST_TMP = PROJECT_ROOT / "tmp" / "pytest"
LOCAL_TEST_TMP.mkdir(parents=True, exist_ok=True)
tempfile.tempdir = str(LOCAL_TEST_TMP)
_tmp = tempfile.mkdtemp(prefix="autorax_test_", dir=LOCAL_TEST_TMP)
FIXTURE = PROJECT_ROOT / "data" / "samples" / "dataco_fixture.csv"
# Tests drop and recreate tables. Always use a new SQLite database.
os.environ["DATABASE_URL"] = f"sqlite:///{pathlib.Path(_tmp).as_posix()}/test.db"
os.environ["MANAGED_KNOWLEDGE_DIR"] = str(pathlib.Path(_tmp) / "knowledge")
os.environ["LLM_PROVIDER"] = "none"
os.environ["RETRIEVAL_BACKEND"] = "bm25"
os.environ["OPENAI_API_KEY"] = ""
os.environ["N8N_APPROVAL_FOLLOWUP_WEBHOOK_URL"] = ""
os.environ["N8N_OPERATIONAL_SUBMISSION_WEBHOOK_URL"] = ""
os.environ["N8N_ORDER_PROCESSING_WEBHOOK_URL"] = ""
os.environ["N8N_REVIEW_SYNC_WEBHOOK_URL"] = ""
os.environ["N8N_ORDER_PROCESSING_TOKEN_FILE"] = ""
os.environ["N8N_OPERATIONAL_TOKEN_FILE"] = ""
os.environ["N8N_KNOWLEDGE_WEBHOOK_URL"] = ""
os.environ["N8N_OPERATIONAL_CHAT_WEBHOOK_URL"] = ""
os.environ["REPLAY_CSV"] = str(FIXTURE)
os.environ["REPLAY_DATA_CLASS"] = "synthetic_test"
os.environ["REPLAY_SOURCE_DATASET"] = "dataco_fixture_synthetic.csv"
os.environ["REPLAY_REMOVED_ROWS"] = "5"  # pretend original row 5 was de-duplicated away
os.environ["ADMIN_TOKEN"] = "test-admin"
os.environ["TWIN_DATA_DIR"] = str(pathlib.Path(__file__).resolve().parent / "data" / "twin")  # tiny synthetic pack

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


FEATURES = {  # values from P1 10_Example_Event_Payload.json
    "scheduled_shipping_days": 4, "category_name": "Sporting Goods", "customer_country": "Puerto Rico",
    "customer_segment": "Consumer", "customer_state": "PR", "department_name": "Fitness", "market": "Pacific Asia",
    "order_country": "Indonesia", "order_region": "Southeast Asia", "order_state": "Java Occidental",
    "order_year": 2018, "order_month": 1, "order_day_of_week": 2, "order_hour": 22, "product_category_id": 73,
    "product_card_id": 1360, "product_price": 327.75, "item_quantity": 1, "item_discount_rate": 0.039999999,
    "shipping_mode": "Standard Class",
}


def make_event(event_id="manual-1", **over):
    ev = {
        "event_id": event_id,
        "source_dataset": "test_events",
        "source_record_id": f"src-{event_id}",
        "data_class": "synthetic_test",
        "features": dict(FEATURES),
        "target_late_delivery": 1,
    }
    ev.update(over)
    return ev
