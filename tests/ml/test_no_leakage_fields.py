"""Fails if any leakage/PII/v1-excluded field reaches features, the model artifact, API payloads or LLM prompts."""
import json
import re

import pytest

from ml.schema import EXCLUDED, FEATURES, REPO

ART_META = REPO / "artifacts/late_delivery_v1/metadata.json"
PROMPT_DIRS = [REPO / "prompts", REPO / "backend/app/prompts", REPO / "knowledge/prompts"]


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


EXCLUDED_NORM = {_norm(n) for n in EXCLUDED}


def test_feature_schema_has_no_excluded_fields():
    assert not EXCLUDED_NORM & {_norm(f) for f in FEATURES}
    assert len(FEATURES) == 20 and len(set(FEATURES)) == 20


@pytest.mark.skipif(not ART_META.exists(), reason="run python -m ml.train first")
def test_model_artifact_uses_only_schema_features():
    meta = json.loads(ART_META.read_text())
    assert meta["feature_order"] == FEATURES
    assert not EXCLUDED_NORM & {_norm(f) for f in meta["feature_order"]}


def test_api_feature_payload_matches_schema():
    from app.schemas import FeaturesV1
    fields = set(FeaturesV1.model_fields)
    assert fields == set(FEATURES)
    assert not EXCLUDED_NORM & {_norm(f) for f in fields}


def test_api_never_returns_target():
    from app.schemas import EventOut
    assert "target_late_delivery" not in EventOut.model_fields


def test_prompt_templates_have_no_excluded_fields():
    texts = [p.read_text(encoding="utf-8") for d in PROMPT_DIRS if d.exists() for p in d.rglob("*") if p.is_file()]
    for text in texts:
        words = {_norm(w) for w in re.findall(r"[A-Za-z_][A-Za-z0-9_ ()]*", text)}
        hits = EXCLUDED_NORM & words - {"sales"}  # plain word "sales" may appear in prose
        assert not hits, f"excluded fields in prompt: {hits}"
