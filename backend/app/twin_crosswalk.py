"""Validate an administrator-maintained operational-to-simulation crosswalk."""
import json
from pathlib import Path

from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from .config import settings
from .errors import ApiError
from .models import Event, source_movements
from .twin import data, engine


class Mapping(BaseModel):
    source_dataset: str
    source_record_id: str
    checkpoint_source: str
    checkpoint_id: str
    operational_location: str
    observed_product_card_id: int
    simulation_product_id: str
    simulation_facility_id: str
    simulation_route_id: str
    scenario_id: str
    approval_reference: str


def resolve_mapping(db, event_id):
    path = settings.twin_operational_crosswalk
    if not path:
        return None
    event = db.get(Event,event_id)
    if not event or event.data_class!="operational_input":
        return None
    try:
        file = Path(path)
        if file.stat().st_size > 1_000_000:
            raise ValueError("Crosswalk must be below 1 MB")
        raw = json.loads(file.read_text(encoding="utf-8-sig"))
        if not isinstance(raw,list):
            raise ValueError("Crosswalk must be an array")
        candidates = [Mapping.model_validate(row) for row in raw if isinstance(row,dict)
            and row.get("source_dataset")==event.source_dataset and row.get("source_record_id")==event.source_record_id]
    except (OSError,ValueError,ValidationError):
        raise ApiError(503,"crosswalk_invalid","The configured Digital Twin crosswalk is unavailable or invalid.")
    if not candidates:
        return None
    if len(candidates)!=1:
        raise ApiError(409,"crosswalk_conflict","The order has more than one configured relationship.")
    pair = candidates[0]
    if not pair.approval_reference.strip() or event.features.get("product_card_id") != pair.observed_product_card_id:
        raise ApiError(422,"crosswalk_evidence","The crosswalk lacks approval evidence or matches a different product record.")
    payload = db.scalar(select(source_movements.c.payload).where(source_movements.c.event_id==event_id,
        source_movements.c.source==pair.checkpoint_source,source_movements.c.external_id==pair.checkpoint_id))
    scan = json.loads(payload) if payload else {}
    if scan.get("location") != pair.operational_location:
        raise ApiError(422,"crosswalk_checkpoint","The approved facility relationship has no matching recorded checkpoint.")
    scenario = engine.scenario(pair.scenario_id)
    tables = data.tables()
    route = next((row for row in tables["routes"] if row["route_id"]==pair.simulation_route_id),None)
    facility = any(row["node_id"]==pair.simulation_facility_id for row in tables["nodes"])
    affected = engine.affected(scenario,engine._products())["all"]
    if (not facility or not route or route["product_id"]!=pair.simulation_product_id
            or pair.simulation_facility_id not in (route["from_node_id"],route["to_node_id"])
            or pair.simulation_product_id not in affected):
        raise ApiError(422,"crosswalk_scenario","The scenario, route, product and facility do not match the simulation catalog.")
    return {"scenario_id":pair.scenario_id, "product_id":pair.simulation_product_id,
            "facility_id":pair.simulation_facility_id, "route_id":pair.simulation_route_id,
            "approval_reference":pair.approval_reference,
            "checkpoint":{"source":pair.checkpoint_source,"external_id":pair.checkpoint_id,
                "location":scan["location"],"inventory_units":scan.get("inventory_units"),
                "capacity_units":scan.get("capacity_units")}}
