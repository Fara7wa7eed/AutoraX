"""Operational model monitoring over adjacent prediction cohorts."""
from datetime import datetime, timedelta, timezone
from math import sqrt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Event, Outcome, Prediction
from .predictor import get_predictor

router = APIRouter(prefix="/v1/models", tags=["model monitoring"])


def wilson(errors, total):
    rate = errors / total
    z = 1.96
    scale = 1 + z*z/total
    center = (rate + z*z/(2*total)) / scale
    margin = z * sqrt(rate*(1-rate)/total + z*z/(4*total*total)) / scale
    return center-margin, center+margin


def bucket():
    return {"predictions":0,"score_bins":[0]*5,"shipping_modes":{},"labeled":0,"false_positives":0,"false_negatives":0}


@router.get("/drift")
def drift(days: int = Query(30,ge=7,le=180), db: Session=Depends(get_db)):
    end=datetime.now(timezone.utc)
    boundary=end-timedelta(days=days)
    version=get_predictor().meta["model_version"]
    prior,current=bucket(),bucket()
    rows=db.execute(select(Prediction.created_at,Prediction.risk_score,Prediction.predicted_class,
        Event.features["shipping_mode"].as_string(),Outcome.outcome).join(Event,Event.event_id==Prediction.event_id)
        .outerjoin(Outcome,and_(Outcome.event_id==Event.event_id,Outcome.source=="real"))
        .where(Event.data_class=="operational_input",Prediction.model_version==version,
            Prediction.created_at.between(boundary-timedelta(days=days),end))).yield_per(1000)
    for at,score,pred,mode,outcome in rows:
        at=at if at.tzinfo else at.replace(tzinfo=timezone.utc)
        b=current if at>=boundary else prior
        b["predictions"]+=1
        b["score_bins"][min(4,int(score*5))]+=1
        mode=mode or "Missing"
        b["shipping_modes"][mode]=b["shipping_modes"].get(mode,0)+1
        if outcome in {"delivered_on_time","delivered_late"}:
            b["labeled"]+=1
            b["false_positives"]+=int(pred==1 and outcome=="delivered_on_time")
            b["false_negatives"]+=int(pred==0 and outcome=="delivered_late")
    alert=None
    if min(current["labeled"],prior["labeled"])>=30:
        bounds=[wilson(b["false_positives"]+b["false_negatives"],b["labeled"]) for b in (prior,current)]
        if bounds[1][0]>bounds[0][1]:
            alert="The error rate increased among labeled operational shipments. Review label coverage and shipment mix."
    return {"model_version":version,"window_days":days,"as_of":end,"previous":prior,"current":current,
            "alert":alert,"label_source":"operator-recorded delivery outcomes","minimum_labels_per_window":30}
