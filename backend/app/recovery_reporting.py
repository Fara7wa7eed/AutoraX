"""Metrics for cases opened in a bounded reporting window."""
import csv
from datetime import datetime, timedelta, timezone
from io import StringIO
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Recommendation, handoffs, recovery_cases as cases, recovery_history as history

router = APIRouter(prefix="/v1/recovery", tags=["shipment recovery"])


@router.get("/report")
def report(days: int = Query(30, ge=1, le=365), format: Literal["json","csv"]="json", db: Session=Depends(get_db)):
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    stages = select(history.c.recommendation_id,
        func.min(case((history.c.action.in_(["assigned","awaiting_assignment"]), history.c.at))).label("opened"),
        func.min(case((history.c.action.in_(["approved","rejected"]), history.c.at))).label("decided"),
        func.min(case((history.c.action=="sandbox_handoff_queued",history.c.at))).label("queued"),
        func.min(case((history.c.action=="sandbox_acknowledged",history.c.at))).label("ack")
    ).group_by(history.c.recommendation_id).subquery()
    rows=db.execute(select(Recommendation.event_id, cases.c.deadline, stages.c.opened, stages.c.decided,
        stages.c.queued, stages.c.ack, handoffs.c.outcome).select_from(cases)
        .join(stages,stages.c.recommendation_id==cases.c.recommendation_id)
        .join(Recommendation,Recommendation.recommendation_id==cases.c.recommendation_id)
        .outerjoin(handoffs,handoffs.c.recommendation_id==cases.c.recommendation_id)
        .where(stages.c.opened.between(start,end)))
    count=decided=compliant=acknowledged=finished=successful=failed=0
    approval_seconds=execution_seconds=0.0
    attempts={}
    for row in rows:
        count+=1
        if row.decided:
            decided+=1
            compliant+=int(row.decided<=row.deadline)
            approval_seconds+=(row.decided-row.opened).total_seconds()
        if row.queued:
            attempts[row.event_id]=1+attempts.get(row.event_id,0)
        if row.ack and row.queued:
            acknowledged+=1
            execution_seconds+=(row.ack-row.queued).total_seconds()
        if row.outcome:
            finished+=1
            successful+=int(row.outcome=="successful")
            failed+=int(row.outcome=="unsuccessful")
    metrics={"cases":count,"decisions":decided,"sla_compliance_pct":round(100*compliant/decided,2) if decided else None,
        "mean_decision_minutes":round(approval_seconds/60/decided,2) if decided else None,
        "sandbox_receipts":acknowledged,"mean_sandbox_ack_minutes":round(execution_seconds/60/acknowledged,2) if acknowledged else None,
        "simulated_outcomes":finished,"simulated_successes":successful,"simulated_failures":failed,
        "simulated_success_rate_pct":round(100*successful/finished,2) if finished else None,
        "repeat_intervention_shipments":sum(n>1 for n in attempts.values())}
    if format=="csv":
        out=StringIO()
        writer=csv.writer(out)
        writer.writerow(["cohort_start_utc","cohort_end_utc","metric","value"])
        for name,value in metrics.items():
            writer.writerow([start.isoformat(),end.isoformat(),name,value])
        return Response(out.getvalue(),media_type="text/csv",headers={"Content-Disposition":'attachment; filename="autorax-recovery.csv"'})
    return {"start":start,"end":end,"metrics":metrics}
