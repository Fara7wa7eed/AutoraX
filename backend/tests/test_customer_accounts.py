from conftest import make_event

ADMIN = {"X-Admin-Token":"test-admin"}


def test_named_customer_scope_and_logout(client):
    ids = []
    for index in range(2):
        eid = f"named-{index}"
        assert client.post("/v1/events",json=make_event(eid,data_class="operational_input")).status_code==201
        tracking = client.put(f"/v1/dispatch/orders/{eid}",headers=ADMIN,json=dict(
            stage="Factory",location="Factory A",due="2030-01-01T00:00:00Z",strategy="Monitor",message="Recorded",version=0))
        assert tracking.status_code == 200
        login = dict(login=f"test-{index}", password=f"isolated-account-password-{index}")
        account = client.post("/v1/dispatch/customers",headers=ADMIN,json=login).json()
        assert client.put("/v1/dispatch/customers/"+account["customer_id"]+"/orders",headers=ADMIN,
                          json={"event_ids":[eid]}).status_code==200
        session = client.post("/v1/customer/session",json=login).json()["session"]
        ids.append((eid,session,tracking.json()["access"]))
    eid,session,key=ids[0]
    headers={"X-Customer-Session":session,"X-Customer-Order":eid}
    assert client.get("/v1/customer/orders",headers=headers).json()["items"][0]["event_id"]==eid
    assert len(client.get("/v1/customer/orders",headers=headers).json()["items"])==1
    assert client.get("/v1/customer/order",headers=headers).status_code==200
    assert client.post("/v1/customer/ask",headers=headers,json={"question":"Where is my order?"}).status_code==200
    assert client.post("/v1/customer/support",headers=headers,json={"message":"Please check."}).status_code==201
    own_tickets = client.get("/v1/customer/support",headers=headers)
    assert own_tickets.status_code==200
    assert len(own_tickets.json()["items"])==1
    assert own_tickets.json()["items"][0]["message"]=="Please check."
    assert own_tickets.json()["items"][0]["status"]=="open"
    foreign={**headers,"X-Customer-Order":ids[1][0]}
    assert client.get("/v1/customer/order",headers=foreign).status_code==404
    assert client.post("/v1/customer/ask",headers=foreign,json={"question":"Where?"}).status_code==404
    assert client.post("/v1/customer/support",headers=foreign,json={"message":"Please check."}).status_code==404
    assert client.get("/v1/customer/support",headers=foreign).status_code==404
    assert client.delete("/v1/customer/session",headers=headers).status_code==200
    assert client.get("/v1/customer/order",headers=headers).status_code==401
    assert client.get("/v1/customer/support",headers=headers).status_code==401
    assert client.get("/v1/customer/order",headers={"X-Order-Key":key}).status_code==200
