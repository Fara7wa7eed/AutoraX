"""Recovery recommendation contract (policy APPX-A) and its strict JSON schema for the LLM."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DISCLOSURE = "Replay of historical benchmark data; not a live shipment."
DISCLOSURES = {
    "real_historical_benchmark": DISCLOSURE,
    "synthetic_test": "Synthetic test data; not a live shipment.",
    "operational_input": "User-entered shipment assessment; not a live carrier update or executed shipment change.",
}


def disclosure_for_data_class(data_class: str) -> str:
    return DISCLOSURES.get(data_class, DISCLOSURE)
NOTICE_TEMPLATE = ("We are reviewing the delivery of your order [order reference] to make sure it arrives as promised. "
                   "We will update you if anything changes.")
ActionType = Literal["PRIORITISE", "UPGRADE_MODE", "RESOURCE_SPLIT", "CUSTOMER_NOTICE", "REMEDY_OFFER", "NO_ACTION"]
EvidenceStatus = Literal["sufficient", "partial", "missing", "conflicting"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())


class Action(_Strict):
    action: ActionType
    rationale: str = Field(min_length=1)
    rule_ids: list[str] = Field(min_length=1)
    requires_human_approval: Literal[True] = True
    approver_role: Literal["logistics_planner", "supervisor", "manager", "policy_owner"]
    target_mode: str | None = None  # UPGRADE_MODE only
    notice_text: str | None = None  # CUSTOMER_NOTICE only


class Factor(_Strict):
    factor: str
    value: str
    status: Literal["observed", "hypothesis"]
    note: str


class Recommendation(_Strict):
    risk_summary: str = Field(min_length=1)
    likely_contributing_factors: list[Factor]
    recommended_actions: list[Action] = Field(min_length=1)
    required_follow_up: list[str]
    evidence_used: list[str]
    missing_information: list[str]
    evidence_status: EvidenceStatus
    disclosure: str = Field(min_length=1)
    generated_by: Literal["llm", "policy_fallback"]
    model_version: str
    policy_version: str
    demo_parameters: bool


_KEEP = {"type", "items", "enum", "anyOf", "$ref", "description"}


def _strict(node):
    if isinstance(node, list):
        return [_strict(x) for x in node]
    if not isinstance(node, dict):
        return node
    out = {}
    for k, v in node.items():
        if k in ("properties", "$defs"):
            out[k] = {name: _strict(s) for name, s in v.items()}
        elif k == "const":
            out["enum"] = [v]
        elif k in _KEEP:
            out[k] = _strict(v)
    if "properties" in out:
        out.update(type="object", additionalProperties=False, required=list(out["properties"]))
    return out


def strict_json_schema() -> dict:
    """OpenAI strict mode: every field required, additionalProperties false, no defaults/min constraints."""
    return _strict(Recommendation.model_json_schema())
