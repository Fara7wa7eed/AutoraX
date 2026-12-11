"""Orchestration in one call: replay batch -> predict -> store -> recommend (HIGH) -> alert -> commit.

The backend twin of n8n WF-1, for demos and for running without n8n. It reuses the same endpoint functions,
so every step keeps its idempotency: a crash before commit re-delivers the same batch and nothing is duplicated.
Nothing is executed against orders; recommendations wait for human review (LD-8).
"""
import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from .. import leases, replay
from ..config import settings
from ..db import get_db
from ..errors import ApiError
from ..models import WorkflowExecution
from ..predictor import get_predictor
from ..recommend import service
from ..schemas import AlertIn, PredictionIn, ReplayCommit
from . import events, ops, recommend

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1", tags=["pipeline"])
WORKFLOW = "backend_pipeline_v1"


def _log(db: Session, execution_id: str, status: str, stage: str, error: str | None = None):
    row = db.get(WorkflowExecution, execution_id) or WorkflowExecution(execution_id=execution_id, workflow=WORKFLOW)
    row.status, row.stage, row.error_code = status, stage, error
    if status != "running":
        row.finished_at = datetime.now(timezone.utc)
    db.add(row)
    db.commit()


@router.post("/pipeline/run-batch", dependencies=[Depends(ops.require_batch_operator)])
def run_batch(cursor: str = ops.CursorName, size: int | None = Query(None, ge=1),
              channel: Literal["telegram", "email", "dashboard"] = "dashboard", db: Session = Depends(get_db)) -> dict:
    owner = leases.claim(db, cursor)
    try:
        return _run_batch(cursor, size, channel, db, owner)
    finally:
        leases.release(db, cursor, owner)


def _run_batch(cursor: str, size: int | None, channel: Literal["telegram", "email", "dashboard"],
               db: Session, owner: str) -> dict:
    size = min(size or settings.replay_default_batch_size, settings.replay_max_batch_size)
    _, cur, token, batch = replay.next_batch(db, cursor, size)
    if token is None:
        return {"exhausted": True, "position": cur.position, "processed": 0}
    execution_id = f"pipeline:{token}"
    _log(db, execution_id, "running", "predict")
    p = get_predictor()
    model_version = p.meta["model_version"]
    summary = {"batch_token": token, "execution_id": execution_id, "processed": 0, "quarantined": 0,
               "tiers": {"HIGH": 0, "MEDIUM": 0, "LOW": 0}, "recommendations": 0, "manual_review": 0,
               "alerts_queued": 0, "alerts_duplicate": 0,
               "alerted_event_ids": []}  # new alerts only: what n8n should notify about
    event_ids = [ev.event_id for ev in batch]
    for event_id in event_ids:
        leases.renew(db, cursor, owner)
        db.commit()
        ev = events._event_or_404(db, event_id)
        if ev.status == "quarantined":
            summary["quarantined"] += 1
            continue
        try:
            out = p.predict(ev.features)
            events.save_prediction(event_id, PredictionIn(
                event_id=event_id, predicted_class=out["predicted_class"], risk_score=out["risk_score"],
                model_version=model_version, feature_schema_version=p.meta["feature_schema_version"],
                model_name=p.meta["model_type"], warnings=out["warnings"]), Response(), db)
            summary["processed"] += 1
            summary["tiers"][out["tier"]] += 1
            if out["tier"] != "HIGH":
                continue
            try:
                recommend.generate(recommend.GenerateIn(event_id=event_id), Response(), db)
                summary["recommendations"] += 1
            except ApiError as e:
                if e.code != "manual_review":
                    raise
                summary["manual_review"] += 1
                ev.status_reason = "manual review (LD-17): " + "; ".join(e.details["reasons"])
                db.commit()
                continue
            key = f"{event_id}:{WORKFLOW}:{model_version}"
            res = ops.create_alert(AlertIn(event_id=event_id, channel=channel, idempotency_key=key), Response(), db)
            summary["alerts_duplicate" if res.duplicate else "alerts_queued"] += 1
            if not res.duplicate:
                summary["alerted_event_ids"].append(event_id)
        except ApiError as e:
            db.rollback()
            _log(db, execution_id, "failed", "process_event", e.code)
            raise ApiError(502, "pipeline_failed", "batch stopped before commit; call again to retry the same "
                           "batch (every step is idempotent)", {"event_id": event_id, "cause": e.code})
        except Exception:
            db.rollback()
            log.exception("pipeline failed on %s", event_id)
            _log(db, execution_id, "failed", "process_event", "internal_error")
            raise
    leases.renew(db, cursor, owner)
    state = ops.commit_batch(ReplayCommit(batch_token=token), cursor, db)
    _log(db, execution_id, "succeeded", "commit")
    return {**summary, "exhausted": False, "position": state.position, "total_rows": state.total_rows,
            "data_mode": "historical_replay",
            "disclosure": "Replay of historical benchmark data; not a live shipment."}
