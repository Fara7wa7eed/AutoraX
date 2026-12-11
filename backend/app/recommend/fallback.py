"""Deterministic policy engine for HIGH-tier orders: the fallback when no LLM is configured or it fails."""
from .schema import DISCLOSURE, NOTICE_TEMPLATE, Action, Factor, Recommendation

# Policy APPX-B: late rate by shipping mode in the DataCo clean file.
MODE_LATE_RATE = {"Same Day": "45.7%", "First Class": "95.3%", "Second Class": "76.6%", "Standard Class": "38.1%"}


def build(features: dict, prediction: dict, *, params: dict, evidence_used: list[str], evidence_status: str,
          policy_version: str, extra_missing: list[str] = (), disclosure: str = DISCLOSURE) -> Recommendation:
    mode, model = features["shipping_mode"], prediction["model_version"]
    demo = bool(params.get("demo_values", True))
    z = params.get("review_hours", {}).get("follow_up_Z", "[Z]")
    tight = mode in ("Same Day", "First Class")
    actions = [
        Action(action="PRIORITISE", approver_role="logistics_planner",
               rule_ids=["LD-6", "S6"] + (["LD-5"] if tight else []),
               rationale="Move the order to the front of picking and packing so it is reviewed and handled first"
                         + (" (tight 0-1 day window, LD-5)." if tight else ".")),
        Action(action="CUSTOMER_NOTICE", approver_role="logistics_planner", notice_text=NOTICE_TEMPLATE,
               rule_ids=["LD-6", "LD-9", "LD-10", "LD-11", "LD-12"],
               rationale="Send the approved LD-12 template only; it states no date, carrier status, stock location, "
                         "score or tier. Record the time and approver when sent."),
    ]
    order = params.get("mode_speed_order", [])
    if mode != "Same Day" and mode in order and order.index(mode) > 0:
        target = order[order.index(mode) - 1]
        actions.append(Action(
            action="UPGRADE_MODE", approver_role="supervisor", target_mode=target, rule_ids=["LD-6", "S6"],
            rationale=f"Upgrade from {mode} to {target} only if the order can still ship in time; the extra cost is "
                      "not known to AutoraX and must be confirmed before supervisor approval."))
    factors = [Factor(factor="shipping_mode", value=mode, status="observed",
                      note=f"Dataset late rate for {mode} orders: {MODE_LATE_RATE.get(mode, 'not in APPX-B')} "
                           "(APPX-B). Shipping mode is the dominant factor in the data (LD-3); a historical rate, "
                           "not a forecast for this order.")]
    if mode == "Same Day":
        factors.append(Factor(factor="order_hour", value=str(features["order_hour"]), status="hypothesis",
                              note="Dataset pattern: Same Day orders placed at or after 12:00 were late far more "
                                   "often than morning orders. Not a confirmed cause (LD-3)."))
    follow = [f"Recheck the order at {z} hours and close it with an outcome (LD-7)"
              + (" (demo parameter value)." if demo else "."),
              "A human approves every action before anything is executed; nothing runs automatically (LD-8)."]
    if any(a.action == "UPGRADE_MODE" for a in actions):
        follow.append("Supervisor approval is required for the mode upgrade (S6).")
    missing = ["Live carrier status or ETA: AutoraX has no live feed (LD-16).",
               "Verified inventory record: re-source/split cannot be proposed without one (LD-6, LD-10).",
               "Whether the order can still ship in time.",
               *list(extra_missing)]
    if mode != "Same Day":
        missing.insert(2, "Cost of a mode upgrade (S6).")
    return Recommendation(
        risk_summary=f"Benchmark-model risk score {prediction['risk_score']:.2f} (model {model}) places this order "
                     "in the HIGH tier: review it now; this does not mean it will be late (LD-2, LD-13).",
        likely_contributing_factors=factors, recommended_actions=actions, required_follow_up=follow,
        evidence_used=list(evidence_used), missing_information=missing, evidence_status=evidence_status,
        disclosure=disclosure, generated_by="policy_fallback", model_version=model, policy_version=policy_version,
        demo_parameters=demo)
