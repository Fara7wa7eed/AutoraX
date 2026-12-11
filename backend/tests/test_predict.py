from pathlib import Path

import pytest

from conftest import FEATURES

pytestmark = pytest.mark.skipif(not (Path(__file__).resolve().parents[2] / "artifacts/late_delivery_v1/model.joblib").exists(),
                                reason="run python -m ml.train first")


def test_predict_returns_contract_fields(client):
    r = client.post("/v1/predict/late-delivery", json={"event_id": "ev_test", "features": FEATURES})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tier"] in {"LOW", "MEDIUM", "HIGH"} and 0 <= body["risk_score"] <= 1
    assert body["model_version"] == "late_delivery_v1"
    assert body["score_interpretation"] == "benchmark-model risk score; not necessarily calibrated"


def test_same_day_afternoon_is_high_morning_is_low(client):
    morning = client.post("/v1/predict/late-delivery",
                          json={"features": {**FEATURES, "shipping_mode": "Same Day", "scheduled_shipping_days": 0, "order_hour": 9}})
    evening = client.post("/v1/predict/late-delivery",
                          json={"features": {**FEATURES, "shipping_mode": "Same Day", "scheduled_shipping_days": 0, "order_hour": 15}})
    assert morning.json()["tier"] == "LOW" and evening.json()["tier"] == "HIGH"


def test_unseen_category_warns(client):
    r = client.post("/v1/predict/late-delivery", json={"features": {**FEATURES, "market": "Mars"}})
    assert r.status_code == 200 and any("market" in w for w in r.json()["warnings"])


@pytest.mark.parametrize("bad", [{"order_hour": 24}, {"target_late_delivery": 1}, {"customer_city": "Caguas"}])
def test_invalid_or_leaky_input_is_structured_422(client, bad):
    r = client.post("/v1/predict/late-delivery", json={"features": {**FEATURES, **bad}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_missing_feature_is_422(client):
    f = dict(FEATURES); f.pop("shipping_mode")
    assert client.post("/v1/predict/late-delivery", json={"features": f}).status_code == 422


def test_models_endpoint(client):
    m = client.get("/v1/models").json()[0]
    assert m["model_version"] == "late_delivery_v1" and "Same Day" in m["thresholds"]


def test_unusual_order_warns_manual_review(client):  # LD-17
    for bad in ({"product_price": 99999.0}, {"product_price": 0.0}, {"item_quantity": 5000}, {"shipping_mode": "Teleport"}):
        r = client.post("/v1/predict/late-delivery", json={"features": {**FEATURES, **bad}})
        assert r.status_code == 200 and any("manual review (LD-17)" in w for w in r.json()["warnings"]), bad
    r = client.post("/v1/predict/late-delivery", json={"features": FEATURES})
    assert not any("LD-17" in w for w in r.json()["warnings"])


def test_overlong_text_feature_is_422(client):
    r = client.post("/v1/predict/late-delivery", json={"features": {**FEATURES, "category_name": "x" * 81}})
    assert r.status_code == 422
