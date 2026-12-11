"""Train logistic regression and HGB on the chronological train split, compare on validation, set tier
thresholds from validation, and persist artifacts/late_delivery_v1/. The test split is NOT touched here.

Usage: python -m ml.train [--cost-ratio 1.0] [--watch-discount 0.25]
"""
import os

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, "8")  # this laptop crashes under sustained full load

import argparse
import json
import platform
import sys
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import sklearn
import yaml

from ml.data import load_clean, sha256
from ml.evaluate import cost_threshold, metrics, per_mode
from ml.features import hgb_pipeline, logistic_pipeline
from ml.schema import (CATEGORICAL, DATACO_CLEAN, DATASET_NAME, DATASET_VERSION, FEATURE_SCHEMA_VERSION,
                       FEATURES, MODES, NUMERIC, REPO, TARGET)
from ml.split import TRAIN, VAL, assign_split

MODEL_VERSION = "late_delivery_v1"
ART = REPO / "artifacts" / MODEL_VERSION


def below_normal_priority():
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)


def tier_thresholds(val, score, ratio: float, watch_discount: float) -> dict:
    """HIGH: minimise ratio*FN + FP. MEDIUM: same but a watchlist false alarm costs `watch_discount` of a
    HIGH false alarm, so MEDIUM <= HIGH. Fitted per shipping mode plus a pooled default (policy LD-4)."""
    def pair(y, s):
        hi = cost_threshold(y, s, ratio, 1.0)
        med = min(cost_threshold(y, s, ratio, watch_discount), hi)
        return {"medium": round(med, 6), "high": round(hi, 6)}
    out = {"default": pair(val[TARGET], score)}
    for mode in MODES:
        m = (val["shipping_mode"] == mode).to_numpy()
        out[mode] = pair(val.loc[m, TARGET], score[m])
    return out


def tier(score, modes, thr):
    hi = np.array([thr.get(m, thr["default"])["high"] for m in modes])
    med = np.array([thr.get(m, thr["default"])["medium"] for m in modes])
    return np.where(score >= hi, "HIGH", np.where(score >= med, "MEDIUM", "LOW"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cost-ratio", type=float, default=1.0, help="cost of a missed late order / false alarm")
    ap.add_argument("--watch-discount", type=float, default=0.25)
    args = ap.parse_args()
    below_normal_priority()

    df = load_clean()
    df["split"] = assign_split(df)
    tr, va = df[df.split == TRAIN], df[df.split == VAL].reset_index(drop=True)
    balance = {s: {"rows": int((df.split == s).sum()), "late_rate": round(float(df.loc[df.split == s, TARGET].mean()), 4)}
               for s in ("train", "validation", "test")}

    candidates = {"logistic_regression": logistic_pipeline(), "hist_gradient_boosting": hgb_pipeline()}
    results, fitted = {}, {}
    for name, pipe in candidates.items():
        pipe.fit(tr[FEATURES], tr[TARGET])
        s = pipe.predict_proba(va[FEATURES])[:, 1]
        fitted[name] = (pipe, s)
        results[name] = {"validation@0.5": metrics(va[TARGET], s), "per_mode@0.5": per_mode(va, s)}
        r = results[name]["validation@0.5"]
        print(f"{name:24s} AUC={r['roc_auc']} AP={r['average_precision']} P={r['precision']} R={r['recall']}")

    # Keep the simpler model unless HGB is clearly better on validation AP.
    ap_lr = results["logistic_regression"]["validation@0.5"]["average_precision"]
    ap_hgb = results["hist_gradient_boosting"]["validation@0.5"]["average_precision"]
    chosen = "hist_gradient_boosting" if ap_hgb - ap_lr > 0.005 else "logistic_regression"
    pipe, score = fitted[chosen]

    thr = tier_thresholds(va, score, args.cost_ratio, args.watch_discount)
    tiers = tier(score, va["shipping_mode"].to_numpy(), thr)
    hi = tiers == "HIGH"
    tier_report = {t: {"rows": int((tiers == t).sum()), "late_rate": round(float(va.loc[tiers == t, TARGET].mean()), 4)
                       if (tiers == t).any() else None} for t in ("LOW", "MEDIUM", "HIGH")}
    high_by_mode = {m: metrics(va.loc[(va.shipping_mode == m).to_numpy(), TARGET], hi[(va.shipping_mode == m).to_numpy()].astype(float), 0.5)
                    for m in MODES}

    ART.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, ART / "model.joblib")
    meta = {
        "model_version": MODEL_VERSION, "model_type": chosen, "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "trained_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "numeric_features": NUMERIC, "categorical_features": CATEGORICAL, "feature_order": FEATURES,
        "target": TARGET, "dataset": DATASET_NAME, "dataset_version": DATASET_VERSION,
        "dataset_sha256": sha256(DATACO_CLEAN), "rows_after_dedupe": len(df),
        "split": {"train": "order < 2017-01", "validation": "2017-01..2017-06", "test": ">= 2017-07 (untouched)"},
        "class_balance": balance, "candidates": results, "chosen_rule": "HGB only if validation AP > LR AP + 0.005",
        "thresholds": thr, "cost_ratio_assumed": args.cost_ratio, "watch_discount_assumed": args.watch_discount,
        "validation_tiers": tier_report, "validation_high_tier_by_mode": high_by_mode,
        "score_interpretation": "benchmark-model risk score; not necessarily calibrated",
        "library_versions": {"python": platform.python_version(), "sklearn": sklearn.__version__,
                             "numpy": np.__version__, "pandas": pd.__version__},
    }
    (ART / "metadata.json").write_text(json.dumps(meta, indent=2))

    (REPO / "config").mkdir(exist_ok=True)
    (REPO / "config/thresholds.yaml").write_text(
        "# Generated by ml/train.py from the VALIDATION split (2017-01..06). Demo values: change only via the\n"
        "# model owner (policy LD-20) and log the change. Score is not a probability.\n"
        + yaml.safe_dump({"model_version": MODEL_VERSION, "cost_ratio_assumed": args.cost_ratio,
                          "watch_discount_assumed": args.watch_discount, "thresholds": thr}, sort_keys=False))

    # Golden set: 50 validation events stratified by mode, with offline scores for the serving parity test.
    scored = va.assign(risk_score=score, tier=tiers)
    gold = pd.concat([scored[scored.shipping_mode == m].sample(11 if m == "Same Day" else 13, random_state=7)
                      for m in MODES])
    gold[["event_id", "row_no"] + FEATURES + [TARGET, "risk_score", "tier"]].to_csv(ART / "golden_set.csv", index=False)

    print("chosen:", chosen)
    print("thresholds:", json.dumps(thr))
    print("validation tiers:", json.dumps(tier_report))
    print("HIGH tier by mode:", json.dumps({m: {k: v[k] for k in ("n", "precision", "recall", "flagged_rate")}
                                            for m, v in high_by_mode.items()}))


if __name__ == "__main__":
    main()
