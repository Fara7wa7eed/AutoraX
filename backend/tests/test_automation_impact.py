from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app import models
from app.db import Base, make_engine
from app.routers import ops
from conftest import FEATURES


class ImpactPredictor:
    meta = {"model_version": "impact-model"}

    @staticmethod
    def tier(score, _mode):
        return "HIGH" if score >= 0.5 else "LOW"


def test_automation_impact_uses_confirmed_deliveries_and_keeps_origins_separate(monkeypatch):
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(ops, "get_predictor", ImpactPredictor)
    with Session(engine) as db:
        classes = ("real_historical_benchmark", "synthetic_test", "operational_input")
        for i, data_class in enumerate(classes):
            event_id = f"impact-event-{i}"
            db.add(models.Event(event_id=event_id, event_type="shipment_risk_check", source_dataset="impact-test",
                source_record_id=f"shipment-{i}", event_time=now, ingested_at=now, data_class=data_class,
                schema_version="1.1.0", features=FEATURES, target_late_delivery=None,
                payload_hash=str(i) * 64, status="predicted", updated_at=now))
            db.add(models.Prediction(event_id=event_id, model_version="impact-model", feature_schema_version="1.1.0",
                target_name="target_late_delivery", predicted_class=1 if i != 1 else 0,
                risk_score=0.8 if i != 1 else 0.1, score_interpretation="test", warnings=[]))
        db.flush()
        for alert_id, status in (("delivered-alert", "delivered"), ("legacy-alert", "sent"), ("queued-alert", "pending")):
            db.add(models.Alert(alert_id=alert_id, event_id="impact-event-0", channel="telegram",
                idempotency_key=alert_id, status=status, sent_at=now))
        workflow_rows = [
            ("13-ok", "AutoraX Daily Digest (Email)", "succeeded", "gmail_sent", None),
            ("13-fail", "AutoraX Daily Digest (Email)", "failed", "gmail_send", None),
            ("14-ok", "WF-14 Approved strategy planning handoff", "succeeded", "planner_follow_up_prepared", None),
            ("15-ok", "WF-15 Website test-case follow-up", "succeeded", "planner_notified", "impact-event-2"),
            ("15-fail", "WF-15 Website test-case follow-up", "failed", "telegram_send", "impact-event-2"),
            ("16-ok", "WF-16 Telegram connection test", "succeeded", "message_delivered", None),
            ("1-ok", "WF-1 Replay pipeline", "succeeded", "notifications_confirmed", None),
        ]
        for execution_id, workflow, status, stage, event_id in workflow_rows:
            db.add(models.WorkflowExecution(execution_id=execution_id, workflow=workflow, status=status,
                stage=stage, event_id=event_id, started_at=now, finished_at=now))
        db.add(models.WorkflowExecution(execution_id="17-ok", workflow="WF-17 Persistent CSV order processing",
            status="succeeded", stage="batch_processed_10", started_at=now, finished_at=now))
        db.add(models.WorkflowExecution(execution_id="18-ok", workflow="WF-18 HIGH-risk Telegram review alerts",
            status="succeeded", stage="alerts_queued", started_at=now, finished_at=now))
        db.add(models.WorkflowExecution(execution_id="rag-ok", workflow="RAG_autorax",
            status="succeeded", stage="qdrant_indexed", started_at=now, finished_at=now))
        db.add(models.ScenarioRun(scenario_id="CASE-A", strategy_id="STRAT-01", seed=1, data_mode="simulation",
            source_dataset="twin-test", schema_version="v1_1", params={}, metrics={}, created_at=now))
        db.add(models.StrategySelection(scenario_id="CASE-A", strategy_id="STRAT-01", scenario_run_ids={"STRAT-01": "run"},
            status="selected", created_at=now, updated_at=now))
        for index, status in enumerate(("pending_review", "approved", "rejected")):
            db.add(models.DisruptionRecommendation(scenario_id=f"CASE-{index}", scenario_run_ids={}, payload={},
                status=status, created_at=now, reviewed_at=now if status != "pending_review" else None))
        db.commit()

        result = ops.automation_impact(days=30, shipment_status=None, db=db)
        filtered = ops.automation_impact(days=30, shipment_status="analyzed", db=db)

    engine.dispose()
    assert result["shipments"]["total_processed"] == 3
    assert result["shipments"]["historical_replay"]["risks_detected"] == 1
    assert result["shipments"]["operational_shipments"]["risks_detected"] == 1
    assert result["notifications"]["telegram_delivered"]["historical_replay"] == 1  # ignores legacy "sent"
    assert result["notifications"]["telegram_delivered"]["operational_shipments"] == 1
    assert result["notifications"]["telegram_delivered"]["test_messages"] == 1
    assert result["notifications"]["gmail_reports_delivered"] == 1
    assert result["strategies"]["selected"] == result["strategies"]["approved"] == result["strategies"]["pending"] == 1
    assert result["strategies"]["applied"] is None and result["automation"]["time_saved_minutes"] is None
    assert result["automation"]["succeeded"] == 8 and result["automation"]["failed"] == 2
    assert result["automation"]["success_rate_pct"] == 80.0
    assert result["workflows"]["order_processing"]["succeeded"] == 1
    assert result["workflows"]["telegram_alerts"]["succeeded"] == 1
    assert result["workflows"]["rag_ingestion"]["succeeded"] == 1
    assert filtered["shipments"]["total_processed"] == 0
    assert filtered["automation"]["total_recorded"] == result["automation"]["total_recorded"]


def test_automation_impact_counts_delivered_operational_telegram_alerts(monkeypatch):
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(ops, "get_predictor", ImpactPredictor)
    with Session(engine) as db:
        db.add(models.Event(event_id="op-alert-1", event_type="shipment_risk_check", source_dataset="operational_shipments",
            source_record_id="OP-1", event_time=now, ingested_at=now, data_class="operational_input",
            schema_version="1.1.0", features=FEATURES, target_late_delivery=None,
            payload_hash="1" * 64, status="analyzed", updated_at=now))
        db.add(models.Prediction(event_id="op-alert-1", model_version="impact-model", feature_schema_version="1.1.0",
            target_name="target_late_delivery", predicted_class=1, risk_score=0.9, score_interpretation="test", warnings=[]))
        db.add(models.Alert(alert_id="op-tg-1", event_id="op-alert-1", channel="telegram",
            idempotency_key="telegram:op-alert-1:initial", status="delivered", sent_at=now, created_at=now))
        db.commit()
        result = ops.automation_impact(days=30, shipment_status=None, db=db)
    engine.dispose()
    assert result["notifications"]["telegram_delivered"]["operational_shipments"] == 1
