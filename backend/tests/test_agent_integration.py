from conftest import make_event
from app.agent_tools import issue
from app.config import settings


def test_operator_policy_and_twin_tools_are_order_scoped(client, monkeypatch):
    monkeypatch.setattr(settings, "n8n_agent_secret", "local-test-signing-secret-" + "z" * 32)
    eid = "twin-tool-order"
    assert client.post("/v1/events",json=make_event(eid,data_class="operational_input")).status_code == 201
    operator = {"X-Agent-Scope":issue(eid,"operator")}
    customer = {"X-Agent-Scope":issue(eid,"customer")}
    twin = "/v1/agent-tools/operator/twin"
    policy = "/v1/agent-tools/operator/policy"
    assert client.get(twin,headers=customer).status_code == 401
    assert client.get(policy,headers=customer,params={"q":"LD-17"}).status_code == 401
    catalog = client.get(twin,headers=operator).json()
    assert catalog["mode"] == "simulation"
    run = client.get(twin,headers=operator,params={"scenario_id":catalog["scenarios"][0]["id"]})
    assert run.status_code == 200, run.text
    assert len(run.json()["alternatives"]) > 1
    reference = client.get(policy,headers=operator,params={"q":"LD-17"})
    assert reference.status_code == 200
    assert reference.json()["document_status"] == "draft for team approval"

def test_customer_support_deduplicates_and_requires_dispatch_credential(client):
    eid = "support-order"
    dispatch = {"X-Admin-Token":"test-admin"}
    assert client.post("/v1/events",json=make_event(eid,data_class="operational_input")).status_code == 201
    order = client.put(f"/v1/dispatch/orders/{eid}", headers=dispatch, json={
        "stage":"Factory","location":"Test hub","due":"2030-01-01T00:00:00Z","strategy":"Monitor","version":0,
        "message":"Received"})
    ticket_url = "/v1/customer/support"
    body = {"message":"Please check my delivery."}
    assert client.post(ticket_url,json=body).status_code == 401
    code = {"X-Order-Key":order.json()["access"]}
    ticket = client.post(ticket_url,json=body,headers=code).json()
    assert client.post(ticket_url,json=body,headers=code).json() == ticket
    queue = "/v1/dispatch/support"
    assert client.get(queue,headers=code).status_code == 401
    assert len(client.get(queue,headers=dispatch).json()) == 1
    assert client.post(queue+"/"+ticket["ticket_id"]+"/ack",headers=dispatch).status_code == 200
    assert client.get(queue,headers=dispatch).json() == []

def test_recorded_delivery_performance_counts_only_operational_orders(client):
    dispatch = {"X-Admin-Token":"test-admin"}
    for eid, kind in (("measured-order","operational_input"),("excluded-replay","synthetic_test")):
        assert client.post("/v1/events",json=make_event(eid,data_class=kind)).status_code == 201
    assert client.put("/v1/dispatch/orders/measured-order",headers=dispatch,json={
        "stage":"Delivered","location":"Market","due":"2020-01-01T00:00:00Z","strategy":"Monitor",
        "message":"Delivered at the market","version":0}).status_code==200
    path="/v1/dispatch/performance"
    assert client.get(path).status_code==401
    stats=client.get(path,headers=dispatch).json()
    assert sum(day["orders"] for day in stats["daily_intake"])==1
    assert stats["delivery"]["late"]==1 and stats["delivery"]["average_late_hours"]>0

def test_approved_knowledge_filters_drafts_and_resolved_cases_for_customer(monkeypatch):
    from app import agent_tools
    monkeypatch.setattr(settings,"autorax_mode","standard")
    monkeypatch.setattr(settings,"n8n_agent_secret","isolated-knowledge-"+"x"*32)
    monkeypatch.setattr(settings,"n8n_approved_knowledge_webhook_url","http://knowledge.invalid")
    def row(kind, approval, visibility, verification=None):
        return {"document":{"pageContent":"Reference","metadata":{"kind":kind,"approval":approval,
            "visibility":visibility,"source":kind+"-"+approval,"version":"1","approval_ref":"approved-1",
            "verification_ref":verification}}}
    records=[row("policy","approved","customer"),row("policy","draft","customer"),
             row("resolved_case","approved","operator","verified-1"),row("resolved_case","approved","operator")]
    class Response:
        def raise_for_status(self): pass
        def json(self): return records
    monkeypatch.setattr(agent_tools.httpx,"post",lambda *args,**kwargs:Response())
    customer=agent_tools.approved_knowledge("delivery policy","customer")["hits"]
    operator=agent_tools.approved_knowledge("delivery policy","operator")["hits"]
    assert [item["kind"] for item in customer]==["policy"]
    assert [item["kind"] for item in operator]==["policy","resolved_case"]
    assert operator[1]["verification_ref"]=="verified-1"

def test_crosswalk_requires_recorded_product_and_checkpoint(client, monkeypatch, tmp_path):
    import json

    monkeypatch.setattr(settings, "n8n_agent_secret", "isolated-crosswalk-" + "x" * 32)
    event = make_event("crosswalk-order", data_class="operational_input")
    eid = event["event_id"]
    admin = {"X-Admin-Token":"test-admin"}
    assert client.post("/v1/events",json=event).status_code==201
    assert client.put(f"/v1/dispatch/orders/{eid}",headers=admin,json={
        "stage":"Factory","location":"Test","due":"2030-01-01T00:00:00Z","strategy":"Monitor",
        "version":0,"message":"Recorded"}).status_code==200
    mapping = tmp_path/"crosswalk.json"
    monkeypatch.setattr(settings,"twin_operational_crosswalk",str(mapping))
    record = dict(source_dataset=event["source_dataset"],source_record_id=event["source_record_id"],
        checkpoint_source="warehouse",checkpoint_id="external-1",operational_location="Fixture warehouse",
        observed_product_card_id=event["features"]["product_card_id"],simulation_product_id="P1",
        simulation_facility_id="W1",simulation_route_id="r:i:P1",scenario_id="CASE-A",approval_reference="fixture-review")
    mapping.write_text(json.dumps([record]),encoding="utf8")
    headers={"X-Agent-Scope":issue(eid,"operator")}
    path="/v1/agent-tools/operator/twin"
    assert client.get(path,headers=headers).status_code==422
    assert client.post("/v1/dispatch/source-movements",headers=admin,json={
        "source":"warehouse","external_id":"external-1","event_id":eid,"occurred_at":"2025-01-01T00:00:00Z",
        "stage":"Storage in","location":"Fixture warehouse","inventory_units":9}).status_code==200
    response=client.get(path,headers=headers)
    assert response.status_code==200,response.text
    assert response.json()["relationship"]["checkpoint"]["inventory_units"]==9
    assert response.json()["mode"]=="simulation"
    assert client.get(path,headers=headers,params={"scenario_id":"CASE-B"}).json()["relationship"] is None
