---
doc_id: late_delivery_policy
title: Late-Delivery Risk Response Policy
version: "1.0"
date: 2026-10-23
status: draft for team approval
source: AutoraX_Late_Delivery_Policy.pdf (transcribed verbatim; one chunk per rule ID or section block)
---

# Late-Delivery Risk Response Policy

AutoraX supply-chain operations policy for the DataCo order-fulfilment scenario.
Version: 1.0 (draft for team approval) · Date: 2026-10-23 · Policy owner: [team to fill in]

Status: this is an operating policy written for the AutoraX prototype. DataCo is a public historical benchmark dataset, so this is a simulated business policy, not the policy of an existing company. Values in [brackets] are proposed parameters for the team to set. Facts quoted from the dataset were checked on the file (180,519 order items, 2015-01 to 2018-01).

## S1 Purpose and scope

This policy says how orders at risk of late delivery are identified, reviewed, escalated and communicated. It applies to orders scored by the AutoraX late-delivery model, to the LLM recovery assistant that proposes actions for them, and to the people who approve those actions.

In scope: order-level late-delivery risk, internal response actions, customer communication, approvals, monitoring.

Out of scope: supplier selection and sourcing, pricing, fraud and payment disputes, and any claim about live carrier or inventory status (AutoraX has no live feed).

## S2 Definitions

| Term | Meaning |
|---|---|
| Late delivery | An order the dataset labels target_late_delivery = 1 (copied from the source's Late_delivery_risk: 1 = late, 0 = not late) |
| Scheduled shipping days | Promised shipping window set by the shipping mode (table below) |
| Risk score | Output of the AutoraX late-delivery model for one order. It is a ranking score from a benchmark model and is not a calibrated real-world probability unless calibration is shown |
| Risk tier | LOW, MEDIUM or HIGH, from thresholds chosen on a validation set (section 4) |
| Replay event | A historical order replayed through the system for demonstration; never a live shipment |

| Shipping mode | Scheduled days | Orders in dataset | Late rate in dataset |
|---|---|---|---|
| Same Day | 0 | 9,737 | 45.7% |
| First Class | 1 | 27,814 | 95.3% |
| Second Class | 2 | 35,216 | 76.6% |
| Standard Class | 4 | 107,752 | 38.1% |

## S3 Roles

| Role | Responsibility |
|---|---|
| Logistics planner | Reviews MEDIUM and HIGH orders, executes approved actions |
| Customer service | Sends approved customer notices |
| Supervisor / approver | Approves actions above the authority limits in section 6 |
| Model owner | Maintains thresholds and monitoring (section 10) |
| Policy owner | Maintains and versions this policy |

Names: [to be assigned]

## S4 Risk tiers and triggers

### LD-1 Tiers

Orders are assigned a tier from the model score using two thresholds: T_medium = [set on validation data] and T_high = [set on validation data]. Thresholds are chosen from the precision-recall trade-off on a validation set that comes after the training period, using a stated cost ratio of a missed late order to a false alarm: [team to set]. They are not hard-coded and are changed only through section 10.

### LD-2 The score is a signal, not a verdict

A HIGH tier means "review this order", not "this order will be late".

### LD-3 Shipping mode is the dominant factor

In the dataset, late rates are 38.1% to 95.3% depending on shipping mode, while they are almost flat across market (54.4% to 55.2%), customer segment (54.7% to 55.1%), department, order quantity and weekday (about 55% in each). Therefore:

- Do not create region-, segment-, category- or weekday-specific rules without new evidence.
- Explanations must not present such factors as causes.

### LD-4 Alert-flood control

Because First Class orders were late 95.3% of the time in the dataset, a model driven by shipping mode can flag nearly every First Class order. If more than [N] HIGH alerts per [day] occur, the model owner reviews whether per-mode thresholds are needed, instead of staff silently ignoring alerts.

### LD-5 Tight windows

For Same Day and First Class orders (0 to 1 scheduled days) the time available to act is short, so MEDIUM and HIGH orders in these modes are reviewed first.

## S5 Required response by tier

| Tier | Required response | Time limit |
|---|---|---|
| LOW | No action. Record the score and tier | – |
| MEDIUM | Add to watchlist. Planner checks order readiness (stock allocated, picked, handed to carrier) and rechecks | Review within [X hours] |
| HIGH | Planner reviews immediately, selects one or more actions from LD-6, and records the decision | Within [Y hours] |

### LD-6 Action options for HIGH orders

Each needs the approval in section 6 where marked:

1. Prioritise handling: move the order to the front of picking and packing.
2. Upgrade shipping mode: only to a faster mode than the current one and only where the order can still ship in time; not available for Same Day. Approval required (cost).
3. Re-source or split shipment: only when stock elsewhere is confirmed by a verified inventory record, never assumed. Approval required.
4. Proactive customer notice: per section 7.
5. Remedy offer (e.g., shipping refund or discount): only as defined in [approved remedy schedule]. Approval required.
6. No action: allowed with a written reason (e.g., order already dispatched on time).

### LD-7 Follow-up

Every HIGH order is rechecked at [Z hours] and closed with an outcome: delivered on time, delivered late, cancelled, or unresolved.

## S6 Approval and escalation

| Action | Approver | Limit |
|---|---|---|
| Prioritise handling, customer notice, no action | Logistics planner | Any |
| Mode upgrade, re-source/split shipment | Supervisor | Extra cost above [amount] or any inventory move |
| Remedy offer | Supervisor, or Manager above [amount] | [amount] |
| Overriding a policy rule | Policy owner | Always, and logged |

### LD-8 Human approval

No recommendation from the AI components is executed automatically. n8n may notify, store and create tasks; actions with cost or customer commitment wait for approval.

## S7 Customer communication

### LD-9 Notice content

A notice may say that the order is being reviewed or prioritised and that the customer will be updated.

### LD-10 Notice limits

A notice must not state a new delivery date, carrier status or stock location unless a verified record supports it.

### LD-11 No score in notices

Do not tell the customer the model's score or tier.

### LD-12 Notice record

Record every notice sent, with time and approver.

Template: "We are reviewing the delivery of your order [order reference] to make sure it arrives as promised. We will update you if anything changes."

## S8 Use of AI outputs

### LD-13 Model score

Always described as a benchmark-model risk score, with the model version.

### LD-14 LLM recommendations

The assistant may only propose actions listed in LD-6, must cite the rule IDs it uses, must separate facts from hypotheses, and must list missing information. It must not invent delivery estimates, inventory, carrier performance, costs or supplier availability.

### LD-15 Disclosure

Demonstration outputs show: "Replay of historical benchmark data; not a live shipment." Any recommendation that depends on unverified data says so.

### LD-16 Unsupported questions

If a question needs data AutoraX does not have (live status, real carrier ETA), the answer says it cannot be determined and what would be needed.

## S9 Exceptions and manual review

### LD-17 Manual review

Send an order to manual review when required fields are missing or invalid, the model is unavailable, or the order is unusual (e.g., price or quantity far outside the dataset's range; dataset item prices run from 10 to 2,000).

### LD-18 Other order statuses

Orders with a different status in the source system (cancelled, suspected fraud, on hold) are handled by their own procedures; this policy does not apply to them.

### LD-19 Model unavailable

If the model is unavailable, planners follow the manual watchlist: review Same Day, First Class and Second Class orders first, since the dataset shows these modes were late most often (45.7% to 95.3%).

## S10 Monitoring and review

| Measure | Purpose | Review |
|---|---|---|
| Late rate by tier and mode | Check the tiers separate risk | [weekly] |
| Alert precision and recall | Check thresholds | [weekly] |
| False alarms per day, alerts per day | Detect alert flood (LD-4) | [weekly] |
| Time from alert to decision | Check response limits | [weekly] |
| Share of HIGH orders with recorded outcome | Check LD-7 compliance | [weekly] |
| Score and feature drift | Trigger retraining review | [monthly] |

### LD-20 Threshold changes

Threshold changes are made only by the model owner, on validation data, with the new values, date and reason recorded and the policy version updated.

### LD-21 Evidence limits

Performance figures from the benchmark are not evidence of performance on a real operation. Real outcomes collected under LD-7 are the evidence for any future claim.

## S11 Parameters the team must set

| Parameter | Used in | Value |
|---|---|---|
| T_medium, T_high | LD-1 | [from validation run] |
| Cost ratio, missed late order vs false alarm | LD-1 | [ ] |
| Alert limit [N] per [day] | LD-4 | [ ] |
| Review time limits [X], [Y], [Z] hours | Section 5, LD-7 | [ ] |
| Cost and remedy approval amounts | Section 6 | [ ] |
| Approved remedy schedule | LD-6 | [ ] |
| Role names | Section 3 | [ ] |

## APPX-A How AI output fields map to this policy

| LLM output field | Must reference |
|---|---|
| risk_summary | LD-2, LD-13 |
| likely_contributing_factors | LD-3 (shipping mode is the only factor with strong support in the dataset; others are hypotheses) |
| recommended_actions | LD-6 only |
| required_follow_up | LD-7, LD-8, section 6 |
| evidence_used | Rule IDs and retrieved record IDs |
| missing_information | LD-10, LD-14, LD-16 |

## APPX-B Dataset evidence behind the rules (DataCo clean file)

| Observation | Value |
|---|---|
| Late rate overall | 54.8% |
| By shipping mode | Same Day 45.7%, First Class 95.3%, Second Class 76.6%, Standard Class 38.1% |
| By market | Africa 54.6%, Europe 55.2%, LATAM 54.4%, Pacific Asia 55.0%, USCA 54.8% |
| By customer segment | Consumer 54.8%, Corporate 54.7%, Home Office 55.1% |
| By payment type | TRANSFER 48.5%; DEBIT 57.2%, PAYMENT 57.5%, CASH 56.6% |
| By item quantity (1 to 5) | 54.3% to 55.1% |
| By weekday | 54.3% to 55.2% |
| Shipping mode and market together | Within each mode, late rates barely vary by market |

Limits of this evidence: DataCo is a retail order dataset with item-level rows, no order ID and no live carrier data. Payment type shows a difference but there is no operational reason in the data to act on it, so this policy does not use it. Statements about causes are hypotheses.
