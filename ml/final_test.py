"""One-time final evaluation of the frozen late_delivery_v1 on the untouched test split (>= 2017-07), plus a
calibration check (Brier score, reliability bins) on validation and test. Nothing is refitted or re-tuned here:
the model and thresholds are loaded as shipped. Writes reports/ml/test_eval.json and a copy next to the model.

python -m ml.final_test
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import yaml
from sklearn.metrics import brier_score_loss

from ml.data import load_clean
from ml.evaluate import metrics, per_mode
from ml.split import TEST, VAL, assign_split
from ml.train import tier

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "artifacts" / "late_delivery_v1"
OUT = ROOT / "reports" / "ml" / "test_eval.json"
TARGET = "target_late_delivery"


def reliability(y, score, bins: int = 10) -> list[dict]:
    y, score = np.asarray(y), np.asarray(score)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(score, edges[1:-1]), 0, bins - 1)
    out = []
    for b in range(bins):
        m = idx == b
        if m.any():
            out.append({"bin": f"{edges[b]:.1f}-{edges[b + 1]:.1f}", "n": int(m.sum()),
                        "mean_score": round(float(score[m].mean()), 4), "late_rate": round(float(y[m].mean()), 4)})
    return out


def tiers(df, score, thr) -> dict:
    t = tier(score, df["shipping_mode"].to_numpy(), thr)
    y = df[TARGET].to_numpy()
    return {name: {"rows": int((t == name).sum()), "share": round(float((t == name).mean()), 4),
                   "late_rate": round(float(y[t == name].mean()), 4) if (t == name).any() else None}
            for name in ("HIGH", "MEDIUM", "LOW")}


def main():
    meta = json.loads((MODEL_DIR / "metadata.json").read_text())
    model = joblib.load(MODEL_DIR / "model.joblib")
    thr = yaml.safe_load((ROOT / "config" / "thresholds.yaml").read_text())["thresholds"]
    df = load_clean()
    df["split"] = assign_split(df)
    res = {"model_version": meta["model_version"], "evaluated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "note": "frozen model and thresholds; test split used once, nothing tuned on it"}
    for name in (VAL, TEST):
        part = df[df.split == name].reset_index(drop=True)
        score = model.predict_proba(part[meta["feature_order"]])[:, 1]
        y = part[TARGET].to_numpy()
        res[name] = {"overall@0.5": metrics(y, score), "per_mode@0.5": per_mode(part, score),
                     "tiers": tiers(part, score, thr),
                     "brier": round(float(brier_score_loss(y, score)), 4),
                     "brier_base_rate": round(float(brier_score_loss(y, np.full(len(y), y.mean()))), 4),
                     "reliability": reliability(y, score)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=2))
    (MODEL_DIR / "test_eval.json").write_text(json.dumps(res, indent=2))  # served by GET /v1/models/evaluation
    t = res[TEST]
    print(f"test ROC-AUC {t['overall@0.5'].get('roc_auc')} AP {t['overall@0.5'].get('average_precision')} "
          f"Brier {t['brier']} (base {t['brier_base_rate']}) -> {OUT}")


if __name__ == "__main__":
    main()
