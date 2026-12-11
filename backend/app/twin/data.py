"""Loads the Lane B tables from the data pack (TWIN_DATA_DIR). Read once per directory, then cached."""
import csv
from functools import lru_cache
from pathlib import Path

from ..config import settings
from ..errors import ApiError

FILES = {
    "nodes": "core/locations_network_nodes.csv", "edges": "core/network_edges.csv", "routes": "core/routes.csv",
    "scenarios": "recovery/scenario_definitions.csv", "strategies": "recovery/recovery_strategies.csv",
    "start_state": "recovery/scenario_start_state.csv", "start_pipeline": "recovery/scenario_start_pipeline.csv",
    "options": "recovery/recovery_options_by_product.csv", "costs": "operations/cost_assumptions.csv",
    "pack_summary": "recovery/scenario_summary.csv",
}


@lru_cache(maxsize=4)
def _load(root: str) -> dict[str, list[dict]]:
    base = Path(root)
    missing = [f for f in FILES.values() if not (base / f).is_file()]
    if missing:
        raise ApiError(503, "twin_data_unavailable", "digital-twin data pack not found; set TWIN_DATA_DIR",
                       {"dir": str(base), "missing": missing})
    out = {}
    for key, rel in FILES.items():
        with open(base / rel, newline="", encoding="utf-8") as f:
            out[key] = list(csv.DictReader(f))
    return out


def tables() -> dict[str, list[dict]]:
    return _load(str(Path(settings.twin_data_dir).resolve()))


def num(value: str | None, default: float = 0.0) -> float:
    return float(value) if value not in (None, "") else default
