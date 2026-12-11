"""Audit the cleaned DataCo file: shape, nulls, duplicates, ranges, per-mode late rates, SHA-256.

Usage: python -m ml.audit_dataco   -> reports/data/dataco_audit.json
"""
import json
from datetime import datetime, timezone

import pandas as pd

from ml.data import sha256
from ml.schema import DATACO_CLEAN, EXCLUDED, FEATURES, REPO, TARGET
from ml.split import assign_split


def audit(path=DATACO_CLEAN) -> dict:
    raw = pd.read_csv(path)
    dup_mask = raw.duplicated(keep="first")
    df = raw[~dup_mask]
    num = df.select_dtypes("number")
    modes = df.groupby("shipping_mode").agg(
        rows=(TARGET, "size"), late_rate=(TARGET, "mean"), scheduled_days=("scheduled_shipping_days", "median"))
    splits = df.assign(split=assign_split(df)).groupby("split")[TARGET].agg(["size", "mean"])
    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "file": str(path.relative_to(path.parents[3])), "sha256": sha256(path),
        "rows": len(raw), "columns": raw.shape[1],
        "exact_duplicates": int(dup_mask.sum()),
        "duplicate_row_numbers_1based": [int(i) + 1 for i in raw.index[dup_mask]],
        "rows_after_dedupe": len(df),
        "null_cells": int(raw.isna().sum().sum()),
        "late_rate": round(float(df[TARGET].mean()), 4),
        "rows_by_year": {int(k): int(v) for k, v in df["order_year"].value_counts().sort_index().items()},
        "ranges": {c: [float(num[c].min()), float(num[c].max())] for c in num.columns},
        "cardinality": {c: int(df[c].nunique()) for c in df.columns},
        "per_mode": {m: {"rows": int(r.rows), "late_rate": round(float(r.late_rate), 4),
                         "scheduled_days": int(r.scheduled_days)} for m, r in modes.iterrows()},
        "splits": {s: {"rows": int(r["size"]), "late_rate": round(float(r["mean"]), 4)} for s, r in splits.iterrows()},
        "schema_v1_features_present": all(c in df.columns for c in FEATURES),
        "excluded_columns_present_in_file": sorted(c for c in df.columns if c in EXCLUDED and c != TARGET),
        "raw_file_checks": "NOT RUN: DataCoSupplyChainDataset.csv (raw) is not in the data pack",
    }


if __name__ == "__main__":
    out = REPO / "reports/data/dataco_audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rep = audit()
    out.write_text(json.dumps(rep, indent=2))
    print(json.dumps({k: rep[k] for k in ("rows", "exact_duplicates", "rows_after_dedupe", "late_rate",
                                          "per_mode", "splits", "excluded_columns_present_in_file")}, indent=1))
