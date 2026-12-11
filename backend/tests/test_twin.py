"""Digital twin: graph ID validation, node-failure impact, scenario engine and /v1/scenarios API (tiny pack)."""
import pytest

from app.twin import engine, graph


def test_graph_builds_and_validates_ids():
    g = graph.graph()
    s = graph.summary(g)
    assert s["products_routed"] == 2 and s["node_types"]["supplier"] == 4 and not s["isolated_network_nodes"]
    with pytest.raises(graph.GraphError, match="unknown to_node_id GHOST"):
        graph.build([{"node_id": "A", "node_type": "supplier"}],
                    [{"edge_id": "e1", "from_node_id": "A", "to_node_id": "GHOST", "edge_type": "x"}], [])


def test_impact_alternate_supplier_keeps_product_served():
    g = graph.graph()
    one = graph.impact(g, ["S1"])
    assert one["affected_products"] == 1 and one["products"][0]["still_served"]
    assert graph.impact(g, ["S1", "ALT1"])["cut_off_products"] == 1
    assert graph.impact(g, ["F1"])["cut_off_products"] == 2  # shared factory: the network is cut


def test_engine_common_random_numbers_and_sensible_ranking():
    r = engine.run("CASE-A", n_replications=6)
    assert r["affected_products"] == ["P1"] == r["affected_by"]["supplier"]
    m = r["metrics"]
    assert m["REF"]["service_level_pct_mean"] >= m["STRAT-00"]["service_level_pct_mean"]
    assert m["STRAT-01"]["service_level_pct_mean"] > m["STRAT-00"]["service_level_pct_mean"]
    assert m["STRAT-05"] == m["STRAT-00"]  # reroute does nothing without a warehouse delay
    assert engine.run("CASE-A", n_replications=6)["metrics"] == m  # deterministic for a seed


def test_scenario_api_persists_and_reuses_runs(client):
    lst = client.get("/v1/scenarios").json()
    assert lst["data_mode"] == "simulation" and len(lst["scenarios"]) == 2
    r = client.post("/v1/scenarios/run", json={"scenario_id": "CASE-B", "n_replications": 4})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["data_mode"] == "simulation" and set(body["run_ids"]) == set(engine.STRATEGIES)
    assert body["ranking"][0]["strategy_id"] == body["best_strategy"] != "REF"
    again = client.post("/v1/scenarios/run", json={"scenario_id": "CASE-B", "n_replications": 4})
    assert again.status_code == 200 and again.json()["run_ids"] == body["run_ids"]
    assert len(client.get("/v1/scenarios/CASE-B").json()["runs"]) == len(engine.STRATEGIES)
    assert client.post("/v1/scenarios/run", json={"scenario_id": "NOPE"}).status_code == 404
    bad = client.post("/v1/scenarios/run", json={"scenario_id": "CASE-A", "strategies": ["STRAT-99"]})
    assert bad.json()["error"]["code"] == "unknown_strategy"
    assert client.get("/v1/twin/graph").json()["data_mode"] == "simulation"
    assert client.post("/v1/twin/impact", json={"remove_nodes": ["X"]}).status_code == 422


def test_strategy_selection_is_persisted_and_bound_to_comparison_runs(client):
    run = client.post("/v1/scenarios/run", json={"scenario_id": "CASE-A", "n_replications": 4}).json()
    body = {"scenario_id": "CASE-A", "strategy_id": "STRAT-01", "run_ids": run["run_ids"]}

    saved = client.put("/v1/scenarios/selection", json=body)
    assert saved.status_code == 200, saved.text
    selected = saved.json()
    assert selected["strategy_id"] == "STRAT-01" and selected["status"] == "selected"
    assert selected["scenario_run_ids"] == run["run_ids"]
    assert selected["execution_performed"] is False
    assert client.get("/v1/scenarios").json()["selections"] == [{k: v for k, v in selected.items() if k != "execution_performed"}]

    body["strategy_id"] = "STRAT-02"
    updated = client.put("/v1/scenarios/selection", json=body).json()
    assert updated["selection_id"] == selected["selection_id"] and updated["strategy_id"] == "STRAT-02"
    assert len(client.get("/v1/scenarios").json()["selections"]) == 1

    invalid = {**body, "strategy_id": "REF"}
    assert client.put("/v1/scenarios/selection", json=invalid).status_code == 422
    mismatch = {**body, "run_ids": {**run["run_ids"], "STRAT-01": run["run_ids"]["STRAT-02"]}}
    assert client.put("/v1/scenarios/selection", json=mismatch).status_code == 409


def test_network_endpoint_lists_linked_nodes_and_every_edge(client):
    n = client.get("/v1/twin/network").json()
    assert n["data_mode"] == "simulation" and len(n["links"]) == 8
    ids = {x["id"] for x in n["nodes"]}
    assert all(link["source"] in ids and link["target"] in ids for link in n["links"])
    assert "P1" not in ids  # product nodes carry no edges
