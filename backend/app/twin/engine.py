"""Scenario engine: daily inventory simulation of the affected products under one disruption scenario, for the
reference run (REF, no disruption) and each recovery strategy STRAT-00..06.

All strategies of a scenario share the same start state (scenario_start_state + start_pipeline) and the same
demand draws per replication (common random numbers), so differences come from the strategy alone.
Replenishment: daily order-up-to policy, target = mean demand x (lead time + REVIEW_SAFETY_DAYS).
Every number is an assumption from the data pack; outputs are simulation, never observed results.
"""
from dataclasses import dataclass, field

import numpy as np

from ..errors import ApiError
from . import data

ENGINE_VERSION = "twin-engine-1"
REVIEW_SAFETY_DAYS = 3
STRATEGIES = ("REF", "STRAT-00", "STRAT-01", "STRAT-02", "STRAT-03", "STRAT-04", "STRAT-05", "STRAT-06")
ALT_SOURCE = {"STRAT-01", "STRAT-04", "STRAT-06"}
SUPPLIER_FAMILIES = {"supplier_failure", "capacity_reduction", "transport_delay", "compound"}


@dataclass
class Product:
    product_id: str
    warehouse: str
    mean_demand: float
    inventory: float
    arrivals: dict[int, float]
    primary_supplier: str
    lead: int  # supplier -> factory -> warehouse, days
    capacity: float
    unit_cost: float
    transport_cost: float
    alt_capacity: float
    alt_unit_cost: float
    alt_transport_cost: float
    holding: float
    shortage: float
    switching: float
    options: dict[str, dict] = field(default_factory=dict)


def _products() -> dict[str, Product]:
    t = data.tables()
    routes: dict[str, dict[str, dict]] = {}
    for r in t["routes"]:
        routes.setdefault(r["product_id"], {}).setdefault(r["route_role"], r)
    costs: dict[tuple, float] = {}
    for c in t["costs"]:
        costs[(c["cost_type"], c["entity_id"])] = data.num(c["amount_assumed"])
    arrivals: dict[str, dict[int, float]] = {}
    for a in t["start_pipeline"]:
        d = arrivals.setdefault(a["product_id"], {})
        day = int(data.num(a["scheduled_arrival_day_offset"]))
        d[day] = d.get(day, 0) + data.num(a["units"])
    options: dict[str, dict] = {}
    for o in t["options"]:
        options.setdefault(o["product_id"], {})[o["strategy_id"]] = o
    out = {}
    for s in t["start_state"]:
        pid = s["product_id"]
        r = routes.get(pid, {})
        prim, alt, internal = r.get("primary"), r.get("alternate"), r.get("internal")
        if prim is None:
            continue
        inbound = data.num(internal["lead_time_days_assumed"]) if internal else 0
        out[pid] = Product(
            product_id=pid, warehouse=s["warehouse_node_id"], mean_demand=data.num(s["mean_demand_units_28d"]),
            inventory=data.num(s["inventory_units"]), arrivals=arrivals.get(pid, {}),
            primary_supplier=prim["from_node_id"],
            lead=int(round(data.num(prim["lead_time_days_assumed"]) + inbound)),
            capacity=data.num(prim["capacity_units_per_day_assumed"]),
            unit_cost=costs.get(("unit_purchase", f"{prim['from_node_id']}|{pid}"), 0.0),
            transport_cost=data.num(prim["transport_cost_usd_per_unit_assumed"]),
            alt_capacity=data.num(alt["capacity_units_per_day_assumed"]) if alt else 0.0,
            alt_unit_cost=costs.get(("unit_purchase", f"{alt['from_node_id']}|{pid}"), 0.0) if alt else 0.0,
            alt_transport_cost=data.num(alt["transport_cost_usd_per_unit_assumed"]) if alt else 0.0,
            holding=costs.get(("holding_cost_per_unit_day", pid), 0.0),
            shortage=costs.get(("shortage_penalty_per_unit", pid), 0.0),
            switching=costs.get(("switching_cost_per_order", pid), 0.0),
            options=options.get(pid, {}))
    return out


def scenario(scenario_id: str) -> dict:
    for s in data.tables()["scenarios"]:
        if s["scenario_id"] == scenario_id:
            return s
    raise ApiError(404, "scenario_not_found", "unknown scenario_id", {"scenario_id": scenario_id})


def affected(sc: dict, products: dict[str, Product]) -> dict[str, set]:
    """Which products each disruption touches. Spike/shortage scenarios name only a count, so the busiest
    products (highest mean demand) are taken, a deterministic stand-in for the data team's selection."""
    sup, wh = sc.get("disrupted_supplier_id"), sc.get("disrupted_warehouse_node_id")
    busiest = sorted(products, key=lambda p: (-products[p].mean_demand, p))
    hit = {"supplier": {p for p, x in products.items() if sup and x.primary_supplier == sup},
           "warehouse": {p for p, x in products.items() if wh and x.warehouse == wh},
           "spike": set(busiest[:int(data.num(sc.get("demand_spike_products_count")))])
           if data.num(sc.get("demand_spike_multiplier")) else set(),
           "shortage": set(busiest[:int(data.num(sc.get("affected_products_count")))])
           if sc["scenario_family"] == "inventory_shortage" else set()}
    hit["all"] = set().union(*hit.values())
    return hit


def _simulate(p: Product, sc: dict, hit: dict, strategy: str, demand: np.ndarray) -> dict:
    start, end = int(data.num(sc["event_start_day"])), int(data.num(sc["event_end_day"]))
    r0, r1 = int(data.num(sc["response_start_day"])), int(data.num(sc["response_end_day"]))
    ref = strategy == "REF"
    pid = p.product_id
    cap_factor = 1 - data.num(sc.get("capacity_reduction_pct_assumed")) / 100 if pid in hit["supplier"] else 1.0
    delay = data.num(sc.get("delay_ratio_assumed"))
    sup_delay = delay if pid in hit["supplier"] else 0.0
    wh_delay = delay if pid in hit["warehouse"] else 0.0
    spike = data.num(sc.get("demand_spike_multiplier"), 1.0) if pid in hit["spike"] else 1.0
    opt = {k: p.options.get(k, {}) for k in ("STRAT-01", "STRAT-02", "STRAT-03", "STRAT-04", "STRAT-05", "STRAT-06")}
    o = opt.get(strategy, {})
    feasible = not ref and strategy != "STRAT-00" and o.get("feasible_assumed") == "1"

    inv = p.inventory * (data.num(sc.get("start_inventory_factor"), 1.0) if pid in hit["shortage"] and not ref else 1)
    if feasible and strategy in ("STRAT-03", "STRAT-06"):
        inv += data.num(o.get("additional_buffer_units_assumed"))
    pipeline = dict(p.arrivals)
    on_order = sum(pipeline.values())
    target = p.mean_demand * (p.lead + REVIEW_SAFETY_DAYS)
    cost = dict(purchase=0.0, transport=0.0, expedite=0.0, switching=0.0, holding=0.0, shortage=0.0)
    unmet_total, stockout_days, switched = 0.0, [], False
    for d in range(len(demand)):
        event = not ref and start <= d <= end
        respond = feasible and r0 <= d <= r1
        got = pipeline.pop(d, 0.0)
        inv += got
        on_order -= got
        want = demand[d] * (spike if event else 1.0)
        sold = min(inv, want)
        inv -= sold
        if want - sold > 1e-9:
            unmet_total += want - sold
            stockout_days.append(d)
        cost["holding"] += inv * p.holding
        q = max(0.0, target - inv - on_order)
        if q <= 0:
            continue
        # STRAT-01/06 switch only when the primary supplier is the one disrupted; STRAT-04 always dual-sources.
        switch = strategy == "STRAT-04" or pid in hit["supplier"]
        alt_share = data.num(o.get("max_coverable_share_of_base_demand")) if respond and switch and strategy in ALT_SOURCE else 0
        lead = p.lead * (1 + (sup_delay + wh_delay if event else 0))
        if respond and strategy == "STRAT-02":
            lead = min(lead, data.num(o.get("expected_lead_time_days_assumed"), lead) * (1 + (wh_delay if event else 0)))
        if respond and strategy == "STRAT-05" and wh_delay:
            lead = data.num(o.get("expected_lead_time_days_assumed"), p.lead)
        q_alt = min(q * alt_share, p.alt_capacity)
        q_prim = min(q - q_alt, p.capacity * (cap_factor if event else 1.0))
        for units, l, unit, transport in ((q_prim, lead, p.unit_cost, p.transport_cost),
                                          (q_alt, data.num(o.get("expected_lead_time_days_assumed"), p.lead),
                                           p.alt_unit_cost, p.alt_transport_cost)):
            if units <= 0:
                continue
            day = d + max(1, int(round(l)))
            pipeline[day] = pipeline.get(day, 0.0) + units
            on_order += units
            cost["purchase"] += units * unit
            cost["transport"] += units * transport
        if respond and (strategy == "STRAT-02" or (strategy == "STRAT-05" and wh_delay)):
            cost["expedite"] += q_prim * data.num(o.get("estimated_extra_cost_usd_per_unit_assumed"))
        if q_alt > 0 and not switched:
            cost["switching"] += p.switching
            switched = True
    cost["shortage"] = unmet_total * p.shortage
    total_demand = float(sum(demand[d] * (spike if not ref and start <= d <= end else 1.0)
                             for d in range(len(demand))))
    return {"demand": total_demand, "unmet": unmet_total, "cost": cost,
            "recovery_days": (stockout_days[-1] - stockout_days[0] + 1) if stockout_days else 0}


def run(scenario_id: str, strategies=STRATEGIES, n_replications: int | None = None, seed: int | None = None) -> dict:
    sc = scenario(scenario_id)
    products = _products()
    hit = affected(sc, products)
    ids = sorted(hit["all"])
    if not ids:
        raise ApiError(422, "no_affected_products", "scenario touches no product in the start state",
                       {"scenario_id": scenario_id})
    n = n_replications or int(data.num(sc.get("n_replications"), 30))
    seed = int(data.num(sc.get("random_seed"), 0)) if seed is None else seed
    horizon = int(data.num(sc.get("horizon_days"), 35))
    reps = {s: [] for s in strategies}
    for rep in range(n):
        rng = np.random.default_rng([seed, rep])
        draws = {pid: rng.poisson(products[pid].mean_demand, horizon).astype(float) for pid in ids}
        for s in strategies:
            per = [_simulate(products[pid], sc, hit, s, draws[pid]) for pid in ids]
            demand, unmet = sum(x["demand"] for x in per), sum(x["unmet"] for x in per)
            costs = {k: sum(x["cost"][k] for x in per) for k in per[0]["cost"]}
            reps[s].append({"service_level_pct": 100 * (1 - unmet / demand) if demand else 100.0,
                            "unmet_units": unmet, "total_cost_usd": sum(costs.values()), **{f"{k}_cost_usd": v
                                                                                          for k, v in costs.items()},
                            "products_impacted": sum(x["unmet"] > 0 for x in per),
                            "max_recovery_days": max(x["recovery_days"] for x in per)})
    metrics = {}
    for s, rows in reps.items():
        m = {}
        for k in rows[0]:
            v = np.array([r[k] for r in rows], dtype=float)
            m[f"{k}_mean"] = round(float(v.mean()), 3)
            if k in ("service_level_pct", "total_cost_usd"):
                half = 1.96 * v.std(ddof=1) / np.sqrt(len(v)) if len(v) > 1 else 0.0
                m[f"{k}_ci95"] = [round(float(v.mean() - half), 3), round(float(v.mean() + half), 3)]
        metrics[s] = m
    return {"scenario": sc, "affected_products": ids, "affected_by": {k: sorted(v) for k, v in hit.items()
                                                                       if k != "all" and v},
            "pack_affected_products_count": int(data.num(sc.get("affected_products_count"))),
            "n_replications": n, "seed": seed, "horizon_days": horizon, "engine_version": ENGINE_VERSION,
            "metrics": metrics}


def rank(metrics: dict) -> list[dict]:
    """Strategies by service level (higher first), then cost. REF is the yardstick, not an option."""
    ref = metrics.get("REF", {})
    rows = [{"strategy_id": s, "service_level_pct_mean": m["service_level_pct_mean"],
             "total_cost_usd_mean": m["total_cost_usd_mean"], "unmet_units_mean": m["unmet_units_mean"],
             "service_gap_vs_ref": round(ref.get("service_level_pct_mean", 100) - m["service_level_pct_mean"], 3)}
            for s, m in metrics.items() if s != "REF"]
    return sorted(rows, key=lambda r: (-r["service_level_pct_mean"], r["total_cost_usd_mean"]))
