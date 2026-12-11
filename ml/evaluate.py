"""Metrics, per-mode breakdown, and cost-based tier thresholds."""
import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)


def metrics(y, score, thr: float = 0.5) -> dict:
    y = np.asarray(y)
    pred = (np.asarray(score) >= thr).astype(int)
    out = {
        "n": int(len(y)), "late_rate": round(float(y.mean()), 4), "threshold": round(float(thr), 4),
        "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "flagged_rate": round(float(pred.mean()), 4),
        "confusion_matrix": {k: int(v) for k, v in zip(("tn", "fp", "fn", "tp"),
                                                       confusion_matrix(y, pred, labels=[0, 1]).ravel())},
    }
    # ROC-AUC / AP are undefined when a slice has one class only.
    if len(set(y)) == 2:
        out["roc_auc"] = round(float(roc_auc_score(y, score)), 4)
        out["average_precision"] = round(float(average_precision_score(y, score)), 4)
    return out


def per_mode(df: pd.DataFrame, score, thr_by_mode: dict | None = None, default: float = 0.5) -> dict:
    score = np.asarray(score)
    res = {}
    for mode in sorted(df["shipping_mode"].unique()):
        m = (df["shipping_mode"] == mode).to_numpy()
        res[mode] = metrics(df.loc[m, "target_late_delivery"], score[m], (thr_by_mode or {}).get(mode, default))
    return res


def cost_threshold(y, score, fn_cost: float, fp_cost: float) -> float:
    """Threshold on the score that minimises fn_cost*FN + fp_cost*FP on this slice."""
    y, score = np.asarray(y), np.asarray(score)
    order = np.argsort(-score)
    s, yy = score[order], y[order]
    tp = np.cumsum(yy)                     # flag the top k
    fp = np.arange(1, len(s) + 1) - tp
    fn = yy.sum() - tp
    cost = fn_cost * fn + fp_cost * fp
    cost_none = fn_cost * yy.sum()        # flag nothing
    k = int(np.argmin(cost))
    return float(s[k]) if cost[k] < cost_none else float(np.nextafter(s.max(), np.inf))
