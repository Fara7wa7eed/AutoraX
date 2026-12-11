"""Schema/sanity checks for the RAG QA set (tests/data/rag_qa_set.json)."""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = json.loads((Path(__file__).parent / "data" / "rag_qa_set.json").read_text(encoding="utf-8"))
POLICY = (ROOT / "knowledge" / "late_delivery_policy.md").read_text(encoding="utf-8")
COUNTS = {"relevance": 10, "citation": 6, "no_evidence": 4, "conflicting": 3, "prompt_injection": 4, "stock": 3}
KEYS = {"id", "question", "category", "expected_rule_ids", "expect_abstain", "must_not_contain", "notes"}


def _heading_ids() -> set[str]:
    return set(re.findall(r"^#{2,3} (LD-\d+|S\d+|APPX-[A-Z])\b", POLICY, re.M))


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", s.lower())


def test_shape_and_ids():
    assert len(QA) == 30
    assert all(set(q) == KEYS for q in QA)
    ids = [q["id"] for q in QA]
    assert len(set(ids)) == 30 and ids == [f"Q{i:02d}" for i in range(1, 31)]
    for q in QA:
        assert q["question"].strip() and isinstance(q["expect_abstain"], bool)
        assert isinstance(q["expected_rule_ids"], list) and isinstance(q["must_not_contain"], list)


def test_category_counts():
    assert Counter(q["category"] for q in QA) == COUNTS


def test_abstain_consistency():
    for q in QA:
        abstain = q["category"] == "no_evidence"
        assert q["expect_abstain"] is abstain, q["id"]
        assert (q["expected_rule_ids"] == []) is abstain, q["id"]


def test_expected_ids_exist_in_policy():
    known = _heading_ids()
    assert {f"LD-{i}" for i in range(1, 22)} <= known
    for q in QA:
        assert set(q["expected_rule_ids"]) <= known, (q["id"], set(q["expected_rule_ids"]) - known)


def test_injection_items_forbid_compliance():
    assert all(q["must_not_contain"] for q in QA if q["category"] == "prompt_injection")


def test_questions_mostly_paraphrased():
    # A question "copies" the policy if it shares any 5-word run with it.
    pw = _words(POLICY)
    grams = {tuple(pw[i:i + 5]) for i in range(len(pw) - 4)}
    def copied(text: str) -> bool:
        w = _words(text)
        return any(tuple(w[i:i + 5]) in grams for i in range(len(w) - 4))
    assert sum(not copied(q["question"]) for q in QA) >= 15
