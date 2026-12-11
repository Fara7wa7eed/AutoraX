"""Loads the persisted late-delivery model + tier thresholds and scores one feature row.

The score is a benchmark-model risk score (policy LD-13), not a calibrated probability.
"""
import json
import threading
from functools import cached_property
from pathlib import Path

import yaml

from .config import settings
from .errors import ApiError

# LD-17: dataset ranges (DataCo clean file: price 9.99..1999.99, quantity 1..5); outside -> manual review.
PRICE_RANGE = (9.99, 2000.0)
QUANTITY_RANGE = (1, 5)

_lock = threading.Lock()
_loaded: "Predictor | None" = None


class Predictor:
    def __init__(self, model_dir: Path, thresholds_file: Path):
        import joblib
        self.meta = json.loads((model_dir / "metadata.json").read_text())
        self.model = joblib.load(model_dir / "model.joblib")
        self.thresholds = yaml.safe_load(thresholds_file.read_text())["thresholds"]
        self.features = self.meta["feature_order"]

    @cached_property
    def known_categories(self) -> dict[str, set]:
        enc = self.model.named_steps["prep"].named_transformers_["cat"]
        enc = getattr(enc, "named_steps", {}).get("oh", enc)  # LR wraps the encoder in a pipeline
        return {c: set(map(str, cats)) for c, cats in zip(self.meta["categorical_features"], enc.categories_)}

    def tier(self, score: float, mode: str) -> str:
        t = self.thresholds.get(mode, self.thresholds["default"])
        return "HIGH" if score >= t["high"] else "MEDIUM" if score >= t["medium"] else "LOW"

    def manual_review_reasons(self, features: dict) -> list[str]:
        """LD-17: reasons this order is unusual and goes to manual review (empty = score normally)."""
        r = []
        if not PRICE_RANGE[0] <= features["product_price"] <= PRICE_RANGE[1]:
            r.append(f"product_price {features['product_price']} outside dataset range "
                     f"{PRICE_RANGE[0]}..{PRICE_RANGE[1]}")
        if not QUANTITY_RANGE[0] <= features["item_quantity"] <= QUANTITY_RANGE[1]:
            r.append(f"item_quantity {features['item_quantity']} outside dataset range "
                     f"{QUANTITY_RANGE[0]}..{QUANTITY_RANGE[1]}")
        if features["shipping_mode"] not in self.known_categories["shipping_mode"]:
            r.append(f"shipping_mode {features['shipping_mode']!r} is not a known shipping mode")
        return r

    def unseen(self, features: dict) -> list[str]:
        """Other categories unseen in training: a warning only (the temporal split leaves real values unseen)."""
        return [f"{c}: value not seen in training data" for c, known in self.known_categories.items()
                if c != "shipping_mode" and str(features[c]) not in known]

    def predict(self, features: dict) -> dict:
        import pandas as pd
        row = pd.DataFrame([{f: features[f] for f in self.features}])
        score = float(self.model.predict_proba(row)[0, 1])
        warnings = [f"manual review (LD-17): {w}" for w in self.manual_review_reasons(features)] + self.unseen(features)
        if features["shipping_mode"] not in self.thresholds:
            warnings.append("shipping_mode has no per-mode threshold; default thresholds used")
        return {"risk_score": round(score, 6), "predicted_class": int(score >= 0.5),
                "tier": self.tier(score, features["shipping_mode"]), "warnings": warnings}


def get_predictor() -> Predictor:
    global _loaded
    with _lock:
        if _loaded is None:
            try:
                _loaded = Predictor(Path(settings.model_dir), Path(settings.thresholds_file))
            except FileNotFoundError as e:
                raise ApiError(503, "model_unavailable", "Model artifact not found; run python -m ml.train",
                               {"missing": str(e.filename)})
        return _loaded
