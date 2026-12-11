# Model card: late_delivery_v1 (final)

Benchmark-model risk score for DataCo order-items. **Replay of historical benchmark data; not a live shipment.**
All numbers below come from `python -m ml.train` (stored in `artifacts/late_delivery_v1/metadata.json`).

## Data
- `DataCo_clean_ml_dataset.csv`, SHA-256 `e9ce5da4…6e64`, 180,519 rows; 1 exact duplicate removed (original row 53,599) → 180,518.
- Target `target_late_delivery` = source `Late_delivery_risk` ("indicates if sending is late (1), it is not late (0)", DataCo data dictionary).
- **Prediction point:** at order creation, before shipping; uses the 20 schema-v1 features only (`docs/feature_timing.csv`).
- Chronological split (no day field, so month boundaries): train < 2017-01 (125,200 rows, 54.97% late),
  validation 2017-01..06 (30,950, 54.05%), test ≥ 2017-07 (24,368, 55.11%). Test used once, at the end (below).
- Raw DataCo file not in the data pack, so raw-column checks are pending. Licence: **needs verification**.

## Candidates (validation, threshold 0.5)
| Model | ROC-AUC | AP | Precision | Recall |
|---|---|---|---|---|
| Logistic regression (scaled, one-hot) | 0.7231 | 0.7835 | 0.7981 | 0.5554 |
| **HistGradientBoosting (chosen)** | **0.7492** | **0.8002** | **0.8146** | **0.5879** |

Rule: keep LR unless HGB AP is higher by more than 0.005. HGB wins by 0.0167.

## What the score actually captures
Per-mode validation ROC-AUC (HGB): Same Day **0.958**, First Class 0.502, Second Class 0.473, Standard Class 0.508.
- Outside Same Day the model does **not** rank orders within a mode; its overall skill is mostly the mode's base rate.
- Same Day: order hour before 12:00 → 0% late, after 12:00 → 93–98% late (all years). Known at order time, so not
  leakage, but it looks like a rule in how the benchmark was generated. Treat as a dataset pattern, not a real-world cause.
- Market, segment, weekday, quantity: no within-mode signal. Do not present them as causes (brief 3.5).

## Tiers (policy LD-1/LD-4), from validation
Per-mode thresholds minimise `cost_ratio·FN + FP` (HIGH) and `cost_ratio·FN + 0.25·FP` (MEDIUM, cheaper watchlist).
**Demo assumption: cost_ratio = 1.0** (a missed late order costs the same as a false alarm). With 2.0, almost
every order became HIGH (alert flood), so it was rejected. Values in `config/thresholds.yaml`.

| Tier | Validation rows | Late rate |
|---|---|---|
| HIGH | 11,368 (36.7%) | 84.1% |
| MEDIUM | 18,778 (60.7%) | 38.1% |
| LOW | 804 (2.6%) | 0.4% |

In practice: First and Second Class → HIGH, Same Day after noon → HIGH and before noon → LOW, Standard Class → MEDIUM.

## Final test (run once: `python -m ml.final_test` -> `reports/ml/test_eval.json`)
Frozen model and thresholds, nothing tuned on test.

| Split | ROC-AUC | AP | Precision@0.5 | Recall@0.5 | Brier (base rate) |
|---|---|---|---|---|---|
| Validation | 0.7492 | 0.8002 | 0.8146 | 0.5879 | 0.1924 (0.2484) |
| **Test** | **0.7640** | **0.8191** | **0.8284** | **0.6169** | **0.1855 (0.2474)** |

Per-mode test ROC-AUC: Same Day 0.981, First Class 0.488, Second Class 0.488, Standard Class 0.506 (same pattern
as validation). Test tiers: HIGH 38.6% of rows (late rate 85.7%), MEDIUM 58.9% (37.5%), LOW 2.6% (1.1%).
Test is no worse than validation, so the thresholds were not overfitted to validation.

**Calibration:** reliability bins track the diagonal in the crowded bins (0.3-0.4: score 0.37, late 0.37;
0.9-1.0: 0.97 vs 0.94) but not in sparse ones (0.1-0.3 under-predicts by 0.1-0.2). Brier beats the base rate.
Decision: keep calling it a benchmark-model risk score, not a probability.

## Limitations
- Score is not a calibrated probability (see above); never shown as a percentage.
- Benchmark metrics do not prove performance on a real operation (LD-21).
