"""Digital twin API (Lane B): network graph, node-failure impact, and scenario runs persisted to scenario_runs.

Never joined with Lane A events. Every response carries data_mode='simulation' and the disclosure.
"""
from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import ApiError
from ..approval_followup import trigger_approval_followup
from ..models import DisruptionRecommendation, ScenarioRun, StrategySelection, utcnow
from ..twin import DATA_MODE, DISCLOSURE, data, engine, graph
from ..rag.retriever import evidence_status, search as rag_search

router = APIRouter(prefix="/v1", tags=["digital twin"])
SOURCE = "autorax_data_layer_v1_1"


class ImpactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    remove_nodes: list[str] = Field(min_length=1, max_length=20)
    capacity_factor: float = Field(0.0, ge=0, lt=1)


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(min_length=1, max_length=64)
    strategies: list[str] | None = None  # default: REF + STRAT-00..06
    selected_strategy_id: str | None = Field(None, min_length=1, max_length=32)
    n_replications: int | None = Field(None, ge=2, le=100)
    seed: int | None = Field(None, ge=0)


class StrategySelectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(min_length=1, max_length=64)
    strategy_id: str = Field(min_length=1, max_length=32)
    run_ids: dict[str, str] = Field(min_length=1, max_length=8)


class DisruptionReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(pattern="^(approved|rejected)$")
    reviewer: str = Field(min_length=1, max_length=120)
    reason: str | None = Field(None, max_length=2000)
    selected_strategy_id: str | None = Field(None, min_length=1, max_length=32)


def _label(body: dict) -> dict:
    return {"data_mode": DATA_MODE, "disclosure": DISCLOSURE, **body}


@router.get("/twin/graph")
def twin_graph() -> dict:
    return _label(graph.summary(graph.graph()))


@router.get("/twin/network")
def twin_network() -> dict:
    """Nodes and edge records for drawing the network (product nodes are omitted: they carry no edges)."""
    t = data.tables()
    linked = {e[k] for e in t["edges"] for k in ("from_node_id", "to_node_id")}
    nodes = [{"id": n["node_id"], "type": n["node_type"], "name": n["node_name"]} for n in t["nodes"] if n["node_id"] in linked]
    links = [{"source": e["from_node_id"], "target": e["to_node_id"], "type": e["edge_type"], "product": e.get("product_id") or None,
              "primary": e.get("is_primary_path") == "1"} for e in t["edges"]]
    return _label({"nodes": nodes, "links": links})


@router.post("/twin/impact")
def twin_impact(body: ImpactIn) -> dict:
    return _label(graph.impact(graph.graph(), body.remove_nodes, body.capacity_factor))


@router.get("/scenarios")
def list_scenarios(db: Session = Depends(get_db)) -> dict:
    t = data.tables()
    return _label({"scenarios": t["scenarios"],
                   "strategies": [{k: s[k] for k in ("strategy_id", "strategy_name", "strategy_type")}
                                  for s in t["strategies"]],
                   "selections": [_selection_out(s) for s in db.scalars(
                       select(StrategySelection).order_by(StrategySelection.updated_at.desc())).all()]})


def _params(r: dict, strategies: list[str]) -> dict:
    return {"engine_version": r["engine_version"], "n_replications": r["n_replications"],
            "horizon_days": r["horizon_days"], "strategies": strategies, "affected_products": r["affected_products"],
            "affected_by": r["affected_by"], "pack_affected_products_count": r["pack_affected_products_count"]}


@router.post("/scenarios/run", status_code=201)
def run_scenario(body: RunIn, response: Response, db: Session = Depends(get_db)) -> dict:
    strategies = body.strategies or list(engine.STRATEGIES)
    if bad := sorted(set(strategies) - set(engine.STRATEGIES)):
        raise ApiError(422, "unknown_strategy", "unknown strategy_id", {"strategies": bad,
                                                                        "allowed": list(engine.STRATEGIES)})
    if "REF" not in strategies:
        strategies = ["REF", *strategies]  # the yardstick for the service gap
    sc = engine.scenario(body.scenario_id)
    seed = int(data.num(sc.get("random_seed"))) if body.seed is None else body.seed
    n = body.n_replications or int(data.num(sc.get("n_replications"), 30))

    def stored():
        rows = db.scalars(select(ScenarioRun).where(ScenarioRun.scenario_id == body.scenario_id,
                                                    ScenarioRun.seed == seed)).all()
        return {r.strategy_id: r for r in rows if r.params.get("n_replications") == n
                and r.params.get("engine_version") == engine.ENGINE_VERSION}

    have = stored()
    if all(s in have for s in strategies):  # same scenario, seed and engine: deterministic, reuse
        response.status_code = 200
    else:
        r = engine.run(body.scenario_id, [s for s in strategies], n, seed)
        params = _params(r, strategies)
        for s in strategies:
            if s not in have:
                db.add(ScenarioRun(scenario_id=body.scenario_id, strategy_id=s, seed=seed, data_mode=DATA_MODE,
                                   source_dataset=SOURCE, schema_version="v1_1", params=params,
                                   metrics=r["metrics"][s]))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        have = stored()
    metrics = {s: have[s].metrics for s in strategies}
    run_ids = {s: have[s].run_id for s in strategies}
    ranking = engine.rank(metrics)
    return _label({"scenario_id": body.scenario_id, "seed": seed, "n_replications": n, "run_ids": run_ids,
                   "params": have[strategies[0]].params, "metrics": metrics, "ranking": ranking,
                   "best_strategy": ranking[0]["strategy_id"] if ranking else None,
                   "note": "Best = highest simulated service level, then lowest cost. A planner decides; "
                           "nothing is executed."})


def _selection_out(row: StrategySelection) -> dict:
    return {"selection_id": row.selection_id, "scenario_id": row.scenario_id, "strategy_id": row.strategy_id,
            "scenario_run_ids": row.scenario_run_ids, "status": row.status,
            "created_at": row.created_at, "updated_at": row.updated_at}


@router.put("/scenarios/selection")
def save_strategy_selection(body: StrategySelectionIn, db: Session = Depends(get_db)) -> dict:
    """Save one planner choice per scenario, bound to the exact persisted comparison runs."""
    if body.strategy_id not in engine.STRATEGIES or body.strategy_id == "REF":
        raise ApiError(422, "invalid_strategy_selection", "select a recovery strategy from this comparison")
    if set(body.run_ids) != set(engine.STRATEGIES):
        raise ApiError(422, "incomplete_comparison", "selection must reference every strategy and the no-disruption baseline")
    engine.scenario(body.scenario_id)  # validates the scenario ID against the configured data pack
    rows = db.scalars(select(ScenarioRun).where(ScenarioRun.scenario_id == body.scenario_id,
                                               ScenarioRun.run_id.in_(body.run_ids.values()))).all()
    by_id = {row.run_id: row for row in rows}
    for strategy_id, run_id in body.run_ids.items():
        row = by_id.get(run_id)
        if row is None or row.strategy_id != strategy_id:
            raise ApiError(409, "comparison_runs_mismatch", "comparison runs do not match this scenario and strategy set")
        if row.params.get("engine_version") != engine.ENGINE_VERSION:
            raise ApiError(409, "comparison_runs_stale", "rerun this comparison before saving a selection")
    identities = {(row.seed, row.params.get("n_replications"), row.params.get("engine_version")) for row in rows}
    if len(identities) != 1:
        raise ApiError(409, "comparison_runs_mismatch", "comparison runs must use the same simulation settings")

    selection = db.scalars(select(StrategySelection).where(StrategySelection.scenario_id == body.scenario_id)).first()
    now = utcnow()
    if selection is None:
        selection = StrategySelection(scenario_id=body.scenario_id, strategy_id=body.strategy_id,
                                      scenario_run_ids=body.run_ids, status="selected", created_at=now, updated_at=now)
        db.add(selection)
    else:
        selection.strategy_id = body.strategy_id
        selection.scenario_run_ids = body.run_ids
        selection.status = "selected"
        selection.updated_at = now
    db.commit()
    db.refresh(selection)
    return {**_selection_out(selection), "execution_performed": False}


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: str, db: Session = Depends(get_db)) -> dict:
    sc = engine.scenario(scenario_id)
    runs = db.scalars(select(ScenarioRun).where(ScenarioRun.scenario_id == scenario_id)
                      .order_by(ScenarioRun.created_at.desc())).all()
    pack = [row for row in data.tables()["pack_summary"] if row["scenario_id"] == scenario_id]
    return _label({"scenario": sc,
                   "runs": [{"run_id": r.run_id, "strategy_id": r.strategy_id, "seed": r.seed,
                             "created_at": r.created_at, "metrics": r.metrics} for r in runs],
                   "data_pack_reference": pack,
                   "data_pack_note": "scenario_summary.csv from the data team's own engine, shown for comparison."})


@router.post("/disruptions/recommend", status_code=201)
def recommend_disruption(body: RunIn, response: Response, db: Session = Depends(get_db)) -> dict:
    """Combine a persisted Twin run with retrieved knowledge; the output is always approval-gated and non-executing."""
    simulation = run_scenario(body.model_copy(update={"strategies": None}), Response(), db)
    if body.selected_strategy_id:
        selection = db.scalars(select(StrategySelection).where(
            StrategySelection.scenario_id == body.scenario_id)).first()
        if selection is None or selection.strategy_id != body.selected_strategy_id:
            raise ApiError(409, "strategy_not_saved", "save the selected strategy against this full comparison first")
        if selection.scenario_run_ids != simulation["run_ids"]:
            raise ApiError(409, "strategy_comparison_stale", "rerun the full comparison and save the strategy again")
    scenario = engine.scenario(body.scenario_id)
    query = " ".join(str(scenario.get(k) or "") for k in (
        "scenario_family", "disrupted_supplier_id", "disrupted_warehouse_node_id"))
    query += " supply-chain disruption recovery alternative sourcing routing procedure policy"
    hits = rag_search(db, query, k=8)
    evidence = []
    for h in hits:
        c, meta = h.chunk, h.chunk.metadata or {}
        evidence.append({"document_id": c.doc_id, "document_name": meta.get("document_name", c.title),
            "version": c.doc_version, "category": meta.get("category", c.section), "rule_id": c.rule_id,
            "chunk_id": c.chunk_id, "source": meta.get("source", c.doc_id),
            "provenance": meta.get("provenance", "policy source"), "excerpt": c.text[:900], "score": h.score})
    best = simulation.get("best_strategy")
    selected = body.selected_strategy_id or best
    top = next((r for r in simulation["ranking"] if r["strategy_id"] == best), None)
    missing = [] if evidence else ["No indexed recovery or sourcing procedure matched this disruption."]
    recommendation = {"summary": (f"The Digital Twin ranked {best} highest for this simulated scenario. "
        "This is a model result, not confirmation of live supplier, capacity, transit-time or cost conditions."),
        "selected_strategy_id": selected,
        "selected_strategy_reason": ("Selected by the planner; the Digital Twin ranking and trade-offs are shown below."
                                      if body.selected_strategy_id else "Top simulated service-level result, with cost used as a tie-breaker."),
        "scenario_id": body.scenario_id, "affected_nodes": [x for x in (
            scenario.get("disrupted_supplier_id"), scenario.get("disrupted_warehouse_node_id")) if x],
        "digital_twin": {"data_mode": DATA_MODE, "best_simulated_strategy": best,
                         "ranking": [{**r, "max_recovery_days_mean": simulation["metrics"].get(r["strategy_id"], {}).get("max_recovery_days_mean")}
                                     for r in simulation["ranking"]],
                         "best_strategy_metrics": top, "run_ids": simulation["run_ids"],
                         "params": simulation["params"]},
        "knowledge_evidence": evidence, "evidence_status": evidence_status(hits),
        "missing_information": missing, "assumptions": ["Digital Twin metrics are simulation outputs from the configured data pack."],
        "requires_human_approval": True, "execution_performed": False,
        "disclosure": DISCLOSURE}
    # Idempotent for a scenario and the same set of simulation run IDs while the recommendation is pending.
    existing = db.scalars(select(DisruptionRecommendation).where(
        DisruptionRecommendation.scenario_id == body.scenario_id,
        DisruptionRecommendation.status == "pending_review")).all()
    for row in existing:
        if row.scenario_run_ids == simulation["run_ids"]:
            if row.payload.get("selected_strategy_id") != selected:
                row.payload = {**row.payload, "selected_strategy_id": selected,
                    "selected_strategy_reason": ("Selected by the planner; the Digital Twin ranking and trade-offs are shown below."
                        if body.selected_strategy_id else "Top simulated service-level result, with cost used as a tie-breaker.")}
                db.commit()
            response.status_code = 200
            return {"recommendation_id": row.recommendation_id, "status": row.status, "recommendation": row.payload}
    row = DisruptionRecommendation(scenario_id=body.scenario_id, scenario_run_ids=simulation["run_ids"],
        payload=recommendation, status="pending_review")
    db.add(row)
    db.commit()
    return {"recommendation_id": row.recommendation_id, "status": row.status, "recommendation": row.payload}


@router.get("/disruptions/recommendations")
def list_disruption_recommendations(status: str | None = None, limit: int = 100,
                                    db: Session = Depends(get_db)) -> dict:
    if status and status not in {"pending_review", "approved", "rejected"}:
        raise ApiError(422, "invalid_status", "status must be pending_review, approved or rejected")
    if limit < 1 or limit > 500:
        raise ApiError(422, "invalid_limit", "limit must be between 1 and 500")
    query = select(DisruptionRecommendation)
    if status:
        query = query.where(DisruptionRecommendation.status == status)
    rows = db.scalars(query.order_by(DisruptionRecommendation.created_at.desc()).limit(limit)).all()
    return {"recommendations": [{"recommendation_id": r.recommendation_id, "scenario_id": r.scenario_id,
        "status": r.status, "payload": r.payload, "reviewer": r.reviewer, "review_reason": r.review_reason,
        "created_at": r.created_at, "reviewed_at": r.reviewed_at} for r in rows]}


@router.post("/disruptions/recommendations/{recommendation_id}/review")
def review_disruption_recommendation(recommendation_id: str, body: DisruptionReviewIn,
                                     db: Session = Depends(get_db),
                                     x_reviewer_token: str = Header("")) -> dict:
    from ..config import settings
    row = db.get(DisruptionRecommendation, recommendation_id, with_for_update=True)
    if row is None:
        raise ApiError(404, "recommendation_not_found", "disruption recommendation not found")
    if row.status != "pending_review":
        raise ApiError(409, "already_reviewed", "disruption recommendation already has a decision")
    if body.decision == "rejected" and not (body.reason or "").strip():
        raise ApiError(422, "review_reason_required", "a rejection reason is required")
    selected = body.selected_strategy_id or row.payload.get("selected_strategy_id")
    ranking = row.payload.get("digital_twin", {}).get("ranking", [])
    allowed = {item.get("strategy_id") for item in ranking if item.get("strategy_id") != "REF"}
    if body.decision == "approved" and selected not in allowed:
        raise ApiError(422, "strategy_selection_required", "choose one available recovery strategy before approving")
    if selected not in allowed and body.decision == "rejected":
        selected = None
    if selected and body.decision == "approved":
        row.payload = {**row.payload, "selected_strategy_id": selected,
                       "selected_strategy_reason": "Confirmed by the planner for this approval decision."}
    elif body.decision == "rejected":
        row.payload = {**row.payload, "selected_strategy_id": selected}
    reviewer = body.reviewer.strip()
    if settings.require_production_config:
        from ..recovery import reviewer_identity
        reviewer = reviewer_identity(db, x_reviewer_token)
    row.status, row.reviewer = body.decision, reviewer
    row.review_reason, row.reviewed_at = body.reason, utcnow()
    db.commit()
    follow_up = trigger_approval_followup({"review_type": "digital_twin", "recommendation_id": row.recommendation_id,
        "scenario_id": row.scenario_id, "decision": body.decision, "reviewer": row.reviewer,
        "selected_strategy_id": selected, "reason": row.review_reason}) if body.decision == "approved" else "not_applicable"
    return {"recommendation_id": row.recommendation_id, "status": row.status,
            "reviewer": row.reviewer, "review_reason": row.review_reason, "reviewed_at": row.reviewed_at,
            "selected_strategy_id": selected, "follow_up_status": follow_up, "execution_performed": False}
