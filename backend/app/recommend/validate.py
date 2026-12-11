"""Policy checks on a Recommendation (LD-3, LD-6, LD-8, LD-10..LD-15). Returns violations; empty = valid."""
import re

from pydantic import ValidationError

from .schema import DISCLOSURE, NOTICE_TEMPLATE, Recommendation

# Leakage / PII fields of the DataCo source (local copy; the backend container cannot import ml/schema.py).
_EXCLUDED = [
    "target_late_delivery", "late_delivery_risk", "delivery status", "delivery_status", "days for shipping (real)",
    "days_for_shipping_real", "shipping date", "shipping_date", "order status", "order_status", "order profit",
    "order_profit", "order item profit", "benefit per order", "sales", "profit", "customer fname", "customer lname",
    "customer_fname", "customer_lname", "customer email", "customer_email", "customer id", "customer_id",
    "customer password", "customer street", "customer zipcode", "customer_zipcode", "customer_city", "customer city",
    "order_city", "order city", "order id", "order_id", "transaction_type", "transaction type", "product image",
]
_EXCLUDED_RE = re.compile(r"(?<![a-z0-9_])(" + "|".join(re.escape(t) for t in _EXCLUDED) + r")(?![a-z0-9_])", re.I)
_NOTICE_BANNED = re.compile(
    r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[/.-]\d{1,2}\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d"
    r"|\b(today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|within \d+)\b|\beta\b|estimated"
    r"|\b(arrive|arrives|arriving|delivered) (on|by)\b|\bcarrier\b|\b(ups|fedex|dhl|usps)\b|warehouse|\bstock\b"
    r"|inventory|\bscore\b|\btier\b|high risk|\d+(\.\d+)?\s*%", re.I)
_RULE_ID = re.compile(r"^(LD-\d+|S\d+|APPX-[A-Z])$")
# LD-2/LD-13: the score is not a calibrated probability and lateness is never certain.
_PROB_CLAIM = re.compile(r"\d+(\.\d+)?\s*(%|percent)\s*(chance|likelihood|likely|probability|odds|risk)"
                         r"|\b\d+ (in|out of) \d+\b[^.;]{0,40}\blate\b", re.I)
_CERTAIN = ("probability", "will be late", "will arrive late", "likely to be late", "likely to arrive late",
            "is going to be late", "chance of being late", "likelihood of being late", "odds of being late")
# LD-14/LD-16: invented ETAs or day counts, in any free text (not only the notice).
_ETA_CLAIM = re.compile(r"\bexpected (delivery|arrival)\b|\b(arrive|arrives|arriving|delivered|deliver|ship|ships)"
                        r" (in|within) \d+ (hours?|days?)\b|\b(arrive|arrives|arriving|delivered) (on|by) "
                        r"(\d|today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday)", re.I)


def find_leaks(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in _EXCLUDED_RE.finditer(text)})


def redact(text: str) -> str:
    return _EXCLUDED_RE.sub("[excluded field]", text)


def _unhedged(text: str, phrase: str) -> bool:
    """True if `phrase` appears without a negation governing it: same clause, at most three words before
    ("does not mean it will be late" is fine; "not calibrated; the probability is" is not)."""
    for m in re.finditer(re.escape(phrase), text, re.I):
        clause = re.split(r"[.;:,!?()\"]", text[max(0, m.start() - 60):m.start()])[-1]
        if not re.search(r"(\bnot|n't|\bnever|\bno)\b(\s+[\w-]+){0,3}\s*$", clause, re.I):
            return True
    return False


def honesty_issues(text: str) -> list[str]:
    """Probability/certainty and ETA claims (LD-2, LD-13, LD-14, LD-16) in any free text, incl. chat answers."""
    v = []
    if _PROB_CLAIM.search(text) or any(_unhedged(text, p) for p in _CERTAIN):
        v.append("output presents the score as a probability or a certain outcome (LD-2, LD-13)")
    if _ETA_CLAIM.search(text):
        v.append("output states a delivery estimate/ETA AutoraX does not have (LD-14, LD-16)")
    return v


def block_id(evidence: str) -> str:
    return evidence.rsplit(":", 1)[-1]


def validate(rec: Recommendation, *, shipping_mode: str, retrieved_rule_ids: set[str], known_rule_ids: set[str],
             params: dict, expected_disclosure: str = DISCLOSURE) -> list[str]:
    v: list[str] = []
    order = params.get("mode_speed_order", [])
    for i, a in enumerate(rec.recommended_actions):
        tag = f"action[{i}] {a.action}"
        for r in a.rule_ids:
            if r not in known_rule_ids:
                v.append(f"{tag}: rule id {r} does not exist in the policy")
        if "LD-6" not in a.rule_ids:
            v.append(f"{tag}: HIGH-tier actions must cite LD-6")
        if a.requires_human_approval is not True:
            v.append(f"{tag}: requires_human_approval must be true (LD-8)")
        if a.target_mode is not None and a.action != "UPGRADE_MODE":
            v.append(f"{tag}: target_mode is only allowed on UPGRADE_MODE")
        if a.notice_text is not None and a.action != "CUSTOMER_NOTICE":
            v.append(f"{tag}: notice_text is only allowed on CUSTOMER_NOTICE")
        if a.action == "UPGRADE_MODE":
            if shipping_mode == "Same Day":
                v.append(f"{tag}: mode upgrade is not available for Same Day (LD-6.2)")
            elif shipping_mode not in order or a.target_mode not in order \
                    or order.index(a.target_mode) >= order.index(shipping_mode):
                v.append(f"{tag}: target_mode must be strictly faster than {shipping_mode} (LD-6.2)")
            if a.approver_role not in ("supervisor", "manager", "policy_owner"):
                v.append(f"{tag}: mode upgrade needs supervisor approval (S6)")
        elif a.action == "RESOURCE_SPLIT":
            v.append(f"{tag}: re-source/split needs a verified inventory record, which AutoraX does not have (LD-6.3)")
        elif a.action == "REMEDY_OFFER":
            if not params.get("approved_remedy_schedule"):
                v.append(f"{tag}: no approved remedy schedule exists (LD-6.5)")
            if a.approver_role not in ("supervisor", "manager"):
                v.append(f"{tag}: remedy offer needs supervisor approval, or manager above the amount (S6)")
        elif a.action == "CUSTOMER_NOTICE":
            text = a.notice_text or ""
            if text != NOTICE_TEMPLATE:
                v.append(f"{tag}: notice_text must equal the LD-12 template")
            if bad := sorted({m.group(0).lower() for m in _NOTICE_BANNED.finditer(text)}):
                v.append(f"{tag}: notice states a date/ETA/carrier/stock/score/tier ({', '.join(bad)}) (LD-10, LD-11)")
    for f in rec.likely_contributing_factors:
        if f.status == "observed" and f.factor != "shipping_mode":
            v.append(f"factor {f.factor}: only shipping_mode may be 'observed'; others are hypotheses (LD-3)")
    out = rec.model_dump_json()
    v += honesty_issues(out)
    rs = rec.risk_summary
    if "benchmark-model risk score" not in rs.lower() or rec.model_version not in rs:
        v.append("risk_summary must call it a benchmark-model risk score and give the model version (LD-13)")
    if re.search(r"\d\s*(%|percent)", rs, re.I):
        v.append("risk_summary must not show the score as a percentage (LD-13)")
    if not re.search(r"\bLD-(2|13)\b", rs):
        v.append("risk_summary must cite LD-2 or LD-13 (APPX-A)")
    if not rec.missing_information:
        v.append("missing_information must list what is missing (LD-14)")
    follow = " ".join(rec.required_follow_up)
    approvers = {a.approver_role for a in rec.recommended_actions}
    for r in ("LD-7", "LD-8") + (("S6",) if approvers & {"supervisor", "manager"} else ()):
        if not re.search(rf"\b{r}\b", follow):
            v.append(f"required_follow_up must cover {r} (APPX-A)")
    if leaks := find_leaks(out):
        v.append(f"output contains excluded/leakage/PII field names: {', '.join(leaks)}")
    if rec.disclosure != expected_disclosure:
        v.append("disclosure missing (LD-15)")
    if not rec.evidence_used and rec.evidence_status != "missing":
        v.append("evidence_used is empty but evidence_status is not 'missing'")
    for e in rec.evidence_used:
        b = block_id(e)
        if not _RULE_ID.match(b) or b not in retrieved_rule_ids:
            v.append(f"evidence_used {e} was not retrieved")
    return v


def check(rec_dict: dict, **kw) -> list[str]:
    """Validate raw JSON-like output: schema errors first, then policy checks."""
    try:
        rec = Recommendation.model_validate(rec_dict)
    except ValidationError as e:
        return [f"schema: {'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]
    return validate(rec, **kw)

