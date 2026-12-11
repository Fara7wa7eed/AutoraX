from datetime import datetime,timedelta,timezone

from app.db import SessionLocal
from app.models import Event,Outcome,Prediction
from app.predictor import get_predictor


def test_labeled_operational_drift_and_global_search(client):
    version=get_predictor().meta["model_version"]
    now=datetime.now(timezone.utc)
    with SessionLocal() as db:
        for i in range(61):
            key=f"CHECK-{i:02}"
            at=now-timedelta(days=35 if i<30 else 2)
            operational=i!=60
            event=Event(event_id=key,event_type="order",schema_version="v1",source_dataset="monitoring-test",
                source_record_id=key,data_class="operational_input" if operational else "synthetic_test",
                features={"shipping_mode":"Standard Class","category_name":"Office"},payload_hash=key)
            db.add(event);db.flush()
            db.add(Prediction(event_id=key,model_version=version,feature_schema_version="v1",predicted_class=1,
                risk_score=0.9,created_at=at))
            db.add(Outcome(event_id=key,outcome="delivered_late" if i<30 else "delivered_on_time",
                source="real",closed_at=at+timedelta(hours=1)))
        db.commit()
    report=client.get("/v1/models/drift").json()
    assert report["current"]["predictions"]==report["previous"]["predictions"]==30
    assert report["current"]["false_positives"]==30 and report["previous"]["false_positives"]==0
    assert report["alert"] and report["current"]["score_bins"]==[0,0,0,0,30]
    result=client.get("/v1/risk-queue",params={"search":"check-59","source":"operational_input","sort":"reference","limit":1}).json()
    assert result["total"]==1 and result["items"][0]["source_record_id"]=="CHECK-59"
    assert client.get("/v1/risk-queue",params={"search":"%"}).json()["total"]==0
