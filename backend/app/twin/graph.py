"""Supply-network graph (NetworkX): supplier -> factory -> warehouse -> market, one edge set per product.

Edges carry the product they serve (blank = shared, e.g. warehouse -> market). Impact analysis removes nodes
and asks, per product, whether any supplier can still reach a market on that product's edges.
"""
from functools import lru_cache

import networkx as nx

from ..errors import ApiError
from . import data


class GraphError(ValueError):
    pass


def build(nodes: list[dict], edges: list[dict], routes: list[dict]) -> nx.DiGraph:
    """Raises GraphError listing every edge whose endpoint or route is unknown (brief: ID validation)."""
    g = nx.DiGraph()
    for n in nodes:
        g.add_node(n["node_id"], **n)
    route_by_id = {r["route_id"]: r for r in routes}
    bad = []
    for e in edges:
        for end in ("from_node_id", "to_node_id"):
            if e[end] not in g:
                bad.append(f"{e['edge_id']}: unknown {end} {e[end]}")
        if e.get("route_id") and e["route_id"] not in route_by_id:
            bad.append(f"{e['edge_id']}: unknown route {e['route_id']}")
    if bad:
        raise GraphError("; ".join(bad[:20]) + (f" (+{len(bad) - 20} more)" if len(bad) > 20 else ""))
    for e in edges:
        r = route_by_id.get(e.get("route_id"), {})
        key = (e["from_node_id"], e["to_node_id"])
        products = g.edges[key]["products"] if g.has_edge(*key) else set()
        products.add(e.get("product_id") or "*")
        g.add_edge(*key, products=products, edge_type=e["edge_type"],
                   lead_time_days=data.num(r.get("lead_time_days_assumed")),
                   capacity_units_per_day=data.num(r.get("capacity_units_per_day_assumed")))
    return g


@lru_cache(maxsize=2)
def _graph(_key: int) -> nx.DiGraph:
    t = data.tables()
    try:
        return build(t["nodes"], t["edges"], t["routes"])
    except GraphError as e:
        raise ApiError(503, "twin_graph_invalid", "network data failed ID validation", str(e))


def graph() -> nx.DiGraph:
    return _graph(id(data.tables()))


def product_view(g: nx.DiGraph, product: str) -> nx.DiGraph:
    return g.edge_subgraph([(u, v) for u, v, d in g.edges(data=True) if d["products"] & {product, "*"}])


def products(g: nx.DiGraph) -> list[str]:
    return sorted({p for _, _, d in g.edges(data=True) for p in d["products"]} - {"*"})


def summary(g: nx.DiGraph) -> dict:
    types: dict[str, int] = {}
    for _, d in g.nodes(data=True):
        types[d.get("node_type", "unknown")] = types.get(d.get("node_type", "unknown"), 0) + 1
    isolated = [n for n in g.nodes if g.degree(n) == 0 and g.nodes[n].get("node_type") != "product"]
    return {"nodes": g.number_of_nodes(), "links": g.number_of_edges(), "edge_records": len(data.tables()["edges"]),
            "node_types": types,
            "products_routed": len(products(g)), "isolated_network_nodes": isolated}


def impact(g: nx.DiGraph, removed: list[str], capacity_factor: float = 0.0) -> dict:
    """Products hit when `removed` nodes fail (capacity_factor 0) or lose capacity (0 < factor < 1)."""
    unknown = [n for n in removed if n not in g]
    if unknown:
        raise ApiError(422, "unknown_node", "node not in the network graph", {"nodes": unknown})
    rows = []
    for p in products(g):
        view = product_view(g, p)
        hit = [n for n in removed if n in view]
        if not hit:
            continue
        sources = [n for n in view if view.nodes[n].get("node_type") == "supplier"]
        markets = [n for n in view if view.nodes[n].get("node_type") == "market"]
        rest = view.subgraph([n for n in view if n not in removed]) if capacity_factor == 0 else view
        reachable = any(nx.has_path(rest, s, m) for s in sources if s in rest for m in markets if m in rest)
        rows.append({"product_id": p, "via": hit, "still_served": reachable,
                     "needs": None if reachable else "no remaining path; recovery needs a new source or route"})
    return {"removed": removed, "capacity_factor": capacity_factor, "affected_products": len(rows),
            "cut_off_products": sum(not r["still_served"] for r in rows), "products": rows}
