import numpy as np
import pandas as pd
import pytest

from ml.evaluate import cost_threshold
from ml.event_ids import make_event_id
from ml.schema import DATACO_CLEAN, FEATURES, REPO
from ml.split import assign_split

ART = REPO / "artifacts/late_delivery_v1"


def test_event_id_is_stable_and_distinct():
    a = make_event_id("DataCo_clean_ml_dataset.csv", "v1_1", 7)
    assert a == make_event_id("DataCo_clean_ml_dataset.csv", "v1_1", 7)
    assert a.startswith("ev_") and len(a) == 19
    assert a != make_event_id("DataCo_clean_ml_dataset.csv", "v1_1", 8)
    assert a != make_event_id("DataCo_clean_ml_dataset.csv", "v1_2", 7)


def test_chronological_split_boundaries():
    df = pd.DataFrame({"order_year": [2016, 2017, 2017, 2017, 2018], "order_month": [12, 1, 6, 7, 1]})
    assert assign_split(df).tolist() == ["train", "validation", "validation", "test", "test"]


def test_cost_threshold():
    y = np.array([0, 0, 1, 1])
    s = np.array([0.1, 0.2, 0.8, 0.9])
    assert cost_threshold(y, s, 1.0, 1.0) == 0.8                 # perfect separation
    assert cost_threshold(np.zeros(3), np.array([.1, .2, .3]), 1, 1) > 0.3  # nothing worth flagging


@pytest.mark.skipif(not DATACO_CLEAN.exists(), reason="data pack not present")
def test_dedupe_keeps_original_row_numbers():
    from ml.data import load_clean
    df = load_clean()
    assert len(df) == 180518
    assert df["event_id"].is_unique
    assert 53599 not in set(df["row_no"])  # the removed exact duplicate (P1 03_Exact_Duplicate_Review.csv)


@pytest.mark.skipif(not (ART / "model.joblib").exists(), reason="run python -m ml.train first")
def test_serving_parity_on_golden_set():
    import joblib
    gold = pd.read_csv(ART / "golden_set.csv")
    assert len(gold) == 50 and gold["shipping_mode"].nunique() == 4
    model = joblib.load(ART / "model.joblib")
    np.testing.assert_allclose(model.predict_proba(gold[FEATURES])[:, 1], gold["risk_score"], atol=1e-9)
