from types import SimpleNamespace
from app.command import cascade


def test_cascade_cycle_and_supplier():
    seed = SimpleNamespace(event_id="a", order_metadata={"supplier_id": "s"})
    rows = [("a", {}), ("b", {"supplier_id":"s"}), ("c", {"upstream_event_ids":["b","d"]}),
            ("d", {"upstream_event_ids":["c"]}), ("other", {})]
    assert [(r["event_id"],r["depth"]) for r in cascade(seed, rows)] == [("a",0),("b",0),("c",1),("d",2)]


def test_command_access(client):
    assert client.get("/v1/recovery/command").status_code == 401
    assert client.get("/v1/recovery/command",headers={"X-Admin-Token":"test-admin"}).json() == []
