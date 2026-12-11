from datetime import datetime, timezone

import pytest
from fastapi import Response
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models
from app.db import Base, make_engine
from app.routers import events
from app.routers import twin
from app.routers import ops
from app.schemas import AlertDeliveryIn, AlertIn, FeaturesV1, ShipmentAnalyzeIn, TelegramConfirmIn, TelegramFailureIn
from conftest import FEATURES


class StubPredictor:
    meta = {"model_version": "test-model", "feature_schema_version": "test-features", "model_type": "test"}

    def __init__(self, manual_reasons=(), tier="MEDIUM"):
        self.reasons = list(manual_reasons)
        self.tier_value = tier

    def predict(self, features):
        return {"predicted_class": 0, "risk_score": 0.2, "tier": self.tier_value, "warnings": []}

    def manual_review_reasons(self, features):
        return self.reasons

    def tier(self, score, mode):
        return self.tier_value


@pytest.fixture
def db_session():
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def request_body(reference="SHIP-NEW-01"):
    return ShipmentAnalyzeIn(shipment_reference=reference,
        order_datetime=datetime(2026, 11, 20, 9, 30, tzinfo=timezone.utc),
        features=FeaturesV1.model_validate(FEATURES))


def test_new_shipment_is_separate_and_retry_safe(db_session, monkeypatch):
    monkeypatch.setattr(events, "get_predictor", lambda: StubPredictor())
    monkeypatch.setattr(events.recommendation_service, "load_params", lambda: {"demo_values": False, "review_hours": {}})
    triggered = []
    monkeypatch.setattr(events, "trigger_operational_followup",
                        lambda payload, created: triggered.append((payload, created)) or
                        ("accepted" if created else "already_recorded"))
    body = request_body()

    first = events.analyze_shipment(body, Response(), db_session)
    retry_response = Response()
    retry = events.analyze_shipment(body, retry_response, db_session)

    assert first["data_class"] == "operational_input" and first["review_state"] == "scored"
    assert first["manual_review_reasons"] == []
    assert first["required_response"] and first["execution_performed"] is False
    assert retry["event_id"] == first["event_id"] and retry["created"] is False
    assert first["workflow_trigger_status"] == "accepted"
    assert retry["workflow_trigger_status"] == "already_recorded"
    assert [created for _, created in triggered] == [True, False]
    assert len(db_session.scalars(select(models.Event)).all()) == 1


def test_out_of_range_shipment_is_saved_for_manual_review(db_session, monkeypatch):
    monkeypatch.setattr(events, "get_predictor", lambda: StubPredictor(["item price outside the training range"], "HIGH"))
    monkeypatch.setattr(ops, "get_predictor", lambda: StubPredictor(tier="HIGH"))
    followups = []
    monkeypatch.setattr(events, "trigger_operational_followup", lambda payload, created: followups.append(payload) or "accepted")
    body = request_body("SHIP-REVIEW-01")
    result = events.analyze_shipment(body, Response(), db_session)
    stored = db_session.get(models.Event, result["event_id"])

    assert result["review_state"] == "manual_review_required"
    assert result["recommendation_id"] is None
    assert stored.data_class == "operational_input" and stored.status == "quarantined"
    assert followups[0]["telegram_alert_queued"] is True
    assert db_session.scalar(select(models.Alert).where(models.Alert.event_id == stored.event_id)).status == "pending"


def test_telegram_alert_stays_pending_until_delivery_is_confirmed(db_session, monkeypatch):
    monkeypatch.setattr(events, "get_predictor", lambda: StubPredictor())
    monkeypatch.setattr(ops, "get_predictor", lambda: StubPredictor(tier="HIGH"))
    monkeypatch.setattr(events.recommendation_service, "load_params", lambda: {"demo_values": False, "review_hours": {}})
    event = events.analyze_shipment(request_body("SHIP-ALERT-01"), Response(), db_session)
    request = AlertIn(event_id=event["event_id"], channel="telegram", idempotency_key="test-alert-key")

    created = ops.create_alert(request, Response(), db_session)
    pending = ops.pending_alerts(100, db_session)

    assert created.duplicate is False
    assert pending["items"][0]["status"] == "pending"
    claimed = ops.claim_telegram_alert(created.alert_id, db_session)
    result = ops.mark_alerts_delivered(AlertDeliveryIn(alert_ids=[created.alert_id],
        claim_tokens={created.alert_id: claimed["claim_token"]},
        provider_message_ids={created.alert_id: "mock-provider-message"}), db_session)
    assert result["delivered"] == 1
    assert db_session.get(models.Alert, created.alert_id).status == "delivered"
    assert ops.pending_alerts(100, db_session)["items"] == []


def test_telegram_queue_sends_every_unreviewed_high_order_and_stops_after_review(db_session, monkeypatch):
    from datetime import timedelta
    from app import models

    monkeypatch.setattr(ops, "get_predictor", lambda: StubPredictor(tier="HIGH"))
    now = datetime.now(timezone.utc)
    for index in range(205):
        event_id = f"notify-{index:03d}"
        event = models.Event(event_id=event_id, event_type="shipment_risk_check", source_dataset="telegram-tests",
            source_record_id=f"SHIP-{index:03d}", event_time=now, ingested_at=now, data_class="operational_input",
            schema_version="1.1.0", features={**FEATURES, "product_name": f"Training shoe {index}",
                "order_region": "North Africa", "scheduled_shipping_days": 4}, target_late_delivery=None,
            payload_hash=str(index).zfill(64), status="analyzed", updated_at=now)
        db_session.add(event)
        db_session.flush()
        prediction = models.Prediction(event_id=event_id, model_version="test-model", feature_schema_version="test-v1",
            target_name="target_late_delivery", predicted_class=1, risk_score=0.99,
            score_interpretation="test value", warnings=["Higher risk factors were observed"])
        db_session.add(prediction)
        db_session.flush()
        db_session.add(models.Recommendation(event_id=event_id, prediction_id=prediction.prediction_id,
            idempotency_key=f"rec-{index}", risk_summary="Several order details point to a greater chance of late delivery.",
            evidence_status="grounded", payload={"recommended_actions": [{"action": "UPGRADE_MODE",
                "rationale": "A faster shipping method may reduce transit time."}]}, status="pending_review", created_at=now))
    db_session.commit()

    first = ops.sweep_telegram_alerts(db_session)
    assert first["eligible_orders"] == first["alerts_created"] == 205
    assert ops.sweep_telegram_alerts(db_session)["alerts_created"] == 0
    page = ops.due_telegram_alerts(limit=500, offset=0, db=db_session)
    assert len(page["items"]) == 205 and page["has_more"] is False

    class MockTelegram:
        sent = 0
        def send(self, text):
            assert "Order ID: SHIP-" in text and "HIGH delivery risk" in text
            assert "Order name/reference: Training shoe" in text and "Item category: Sporting Goods" in text
            assert "North Africa, Indonesia" in text and "Expected delivery date:" in text
            assert "Several order details" in text and "faster shipping method" in text
            assert "Review status: Awaiting human review" in text and "/events/" in text
            self.sent += 1
            return f"mock-message-{self.sent}"

    provider = MockTelegram()
    alerts = page["items"]
    for item in alerts:
        claimed = ops.claim_telegram_alert(item["alert_id"], db_session)
        assert claimed["eligible"] is True
        assert ops.claim_telegram_alert(item["alert_id"], db_session)["eligible"] is False
        stored = db_session.get(models.Alert, item["alert_id"])
        assert stored.status == "sending" and stored.provider_message_id is None
        message_id = provider.send(claimed["text"])
        ops.confirm_telegram_alert(item["alert_id"], TelegramConfirmIn(claim_token=claimed["claim_token"],
            provider_message_id=message_id), db_session)
    assert provider.sent == 205
    assert db_session.scalar(select(func.count()).select_from(models.Alert).where(models.Alert.status == "delivered")) == 205

    all_alerts = db_session.scalars(select(models.Alert).order_by(models.Alert.alert_id)).all()
    for alert in all_alerts:
        alert.sent_at = now - timedelta(days=2)
    db_session.commit()
    reminded = ops.sweep_telegram_alerts(db_session)
    assert reminded["eligible_orders"] == reminded["alerts_created"] == 205
    reminder_items = ops.due_telegram_alerts(limit=500, offset=0, db=db_session)["items"]
    approved_rec = db_session.scalar(select(models.Recommendation).where(models.Recommendation.event_id == "notify-000"))
    rejected_rec = db_session.scalar(select(models.Recommendation).where(models.Recommendation.event_id == "notify-001"))
    approved_rec.status, rejected_rec.status = "approved", "rejected"
    db_session.commit()
    first_reminder = next(db_session.get(models.Alert, item["alert_id"]) for item in reminder_items
                          if db_session.get(models.Alert, item["alert_id"]).event_id == "notify-000")
    cancelled = ops.claim_telegram_alert(first_reminder.alert_id, db_session)
    assert cancelled["eligible"] is False and first_reminder.status == "cancelled"

    rejected_reminder = next(db_session.get(models.Alert, item["alert_id"]) for item in reminder_items
                             if db_session.get(models.Alert, item["alert_id"]).event_id == "notify-001")
    rejected = ops.claim_telegram_alert(rejected_reminder.alert_id, db_session)
    assert rejected["eligible"] is False and rejected_reminder.status == "cancelled"
    assert ops.sweep_telegram_alerts(db_session)["alerts_created"] == 0

    second_reminder = next(db_session.get(models.Alert, item["alert_id"]) for item in reminder_items
                           if db_session.get(models.Alert, item["alert_id"]).event_id not in {"notify-000", "notify-001"})
    claimed = ops.claim_telegram_alert(second_reminder.alert_id, db_session)
    assert claimed["eligible"] is True
    fail = ops.fail_telegram_alert(second_reminder.alert_id, TelegramFailureIn(claim_token=claimed["claim_token"],
        error="Telegram 429 retry after 90", retry_after_seconds=90), db_session)
    assert fail["retry_after_seconds"] >= 90
    alert = db_session.get(models.Alert, second_reminder.alert_id)
    assert alert.status == "pending" and alert.next_attempt_at > datetime.now(timezone.utc).replace(tzinfo=None)
    alert.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    retry = ops.claim_telegram_alert(second_reminder.alert_id, db_session)
    assert retry["eligible"] is True
    retry_message_id = provider.send(retry["text"])
    ops.confirm_telegram_alert(second_reminder.alert_id, TelegramConfirmIn(claim_token=retry["claim_token"],
        provider_message_id=retry_message_id), db_session)
    assert db_session.get(models.Alert, second_reminder.alert_id).status == "delivered"


def test_shipment_input_requires_every_model_feature():
    features = dict(FEATURES)
    del features["product_card_id"]
    with pytest.raises(ValidationError):
        ShipmentAnalyzeIn(shipment_reference="SHIP-INCOMPLETE", order_datetime=datetime.now(timezone.utc),
                          features=features)


def test_twin_approval_persists_strategy_and_triggers_non_executing_followup(db_session, monkeypatch):
    row = models.DisruptionRecommendation(scenario_id="CASE-A", scenario_run_ids={"STRAT-01": "run-1"},
        payload={"digital_twin": {"ranking": [{"strategy_id": "STRAT-01"}, {"strategy_id": "STRAT-02"}]},
                 "execution_performed": False}, status="pending_review")
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)
    sent = []
    monkeypatch.setattr(twin, "trigger_approval_followup", lambda payload: sent.append(payload) or "triggered")

    result = twin.review_disruption_recommendation(row.recommendation_id,
        twin.DisruptionReviewIn(decision="approved", reviewer="Planner", selected_strategy_id="STRAT-02"), db_session)

    assert result["status"] == "approved" and result["selected_strategy_id"] == "STRAT-02"
    assert result["follow_up_status"] == "triggered" and result["execution_performed"] is False
    assert row.payload["selected_strategy_id"] == "STRAT-02"
    assert sent[0]["selected_strategy_id"] == "STRAT-02"


def test_monitoring_keeps_operational_shipments_out_of_replay_metrics(db_session, monkeypatch):
    from app.routers import outcomes

    monkeypatch.setattr(outcomes, "get_predictor", lambda: StubPredictor())
    now = datetime.now(timezone.utc)
    for index, data_class in enumerate(("synthetic_test", "operational_input")):
        event_id = f"source-{index}"
        db_session.add(models.Event(event_id=event_id, event_type="shipment_risk_check",
            source_dataset=f"source-{index}", source_record_id=f"record-{index}", event_time=now,
            ingested_at=now, data_class=data_class, schema_version="1.1.0", features=FEATURES,
            target_late_delivery=1, payload_hash=str(index) * 64, status="predicted", updated_at=now))
        db_session.add(models.Prediction(event_id=event_id, model_version="test-model",
            feature_schema_version="test-features", target_name="target_late_delivery", predicted_class=0,
            risk_score=0.2, score_interpretation="test", warnings=[]))
    db_session.commit()

    summary = outcomes.monitoring_summary(db_session)

    assert summary["data_mode"] == "synthetic_test"
    assert summary["events_by_status"] == {"predicted": 1}
    assert sum(bucket["predicted"] for bucket in summary["late_rate_by_tier"].values()) == 1
