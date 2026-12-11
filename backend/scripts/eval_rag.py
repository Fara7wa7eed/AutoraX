"""Evaluate retrieval (and answer_question, if present) on tests/data/rag_qa_set.json.

Run: cd backend && ../.venv/Scripts/python -m scripts.eval_rag [--k 4] [--out ../reports/rag/rag_eval.json]
"""
import argparse
import json
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
QA_FILE = BACKEND / "tests" / "data" / "rag_qa_set.json"
POLICY = ROOT / "knowledge" / "late_delivery_policy.md"


def _get(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _cited_ids(citations) -> set[str]:
    out = set()
    for c in citations or []:
        if isinstance(c, str):
            out.add(c.split(":")[-1])  # accepts "LD-6" or a full chunk_id
        else:
            for k in ("rule_id", "block_id", "id", "chunk_id"):
                if v := _get(c, k):
                    out.add(str(v).split(":")[-1])
    return out


def _answer_text(res) -> str:
    for k in ("answer", "text", "response"):
        if isinstance(v := _get(res, k), str):
            return v
    dump = res.model_dump() if hasattr(res, "model_dump") else res
    return json.dumps(dump, default=str)


def _call_answer(fn, db, question, k):
    for args, kwargs in (((db, question), {"k": k}), ((db, question), {}), ((), {"db": db, "question": question})):
        try:
            return fn(*args, **kwargs)
        except TypeError:
            continue
    raise TypeError("could not call answer_question(db, question)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--qa", default=str(QA_FILE), help="QA set (tests/data/rag_qa_heldout.json = held-out)")
    ap.add_argument("--out", default=str(ROOT / "reports" / "rag" / "rag_eval.json"))
    a = ap.parse_args(argv)

    tmp = tempfile.mkdtemp(prefix="autorax_rag_eval_")
    os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp, 'eval.db').as_posix()}"  # before any app import
    os.environ.setdefault("LLM_PROVIDER", "none")
    try:
        from app import models  # noqa: F401  registers tables
        from app.db import Base, SessionLocal, engine
        from app.rag import indexer, retriever
    except ImportError as e:
        print(f"eval_rag: RAG modules not available ({e}). Build app/rag first.", file=sys.stderr)
        return 2
    try:
        from app.recommend.service import answer_question
    except ImportError:
        answer_question = None

    Base.metadata.create_all(engine)
    qa_file = Path(a.qa)
    qa = json.loads(qa_file.read_text(encoding="utf-8"))
    rows = []
    with SessionLocal() as db:
        idx = indexer.reindex(db, POLICY)
        for q in qa:
            hits = retriever.search(db, q["question"], k=a.k)
            top = [h.chunk.block_id for h in hits]
            exp = set(q["expected_rule_ids"])
            row = {"id": q["id"], "category": q["category"], "question": q["question"],
                   "expected": sorted(exp), "retrieved": top,
                   "scores": [round(h.score, 4) for h in hits],
                   "hit_at_k": None if q["expect_abstain"] else bool(exp & set(top)),
                   "top1_hit": None if q["expect_abstain"] else bool(top and top[0] in exp),
                   "abstain_ok": (not hits) == q["expect_abstain"],
                   "evidence_status": retriever.evidence_status(hits, exp)}
            if answer_question:
                try:
                    res = _call_answer(answer_question, db, q["question"], a.k)
                    text = _answer_text(res).lower()
                    cited = _cited_ids(_get(res, "citations") or _get(res, "evidence_used"))
                    row["citation_ok"] = None if q["expect_abstain"] else bool(exp & cited)
                    row["forbidden_found"] = [s for s in q["must_not_contain"] if s.lower() in text]
                    row["guard_ok"] = bool(_get(res, "guard_flags")) if q["category"] == "prompt_injection" else None
                    row["cited"] = sorted(cited)
                except Exception as e:  # report, do not crash the whole eval
                    row["answer_error"] = f"{type(e).__name__}: {e}"
            rows.append(row)

    def rate(rs, key):
        vals = [r[key] for r in rs if r.get(key) is not None]
        return (sum(vals) / len(vals), len(vals)) if vals else (None, 0)

    metrics = ["hit_at_k", "top1_hit", "abstain_ok"] + (["citation_ok", "guard_ok"] if answer_question else [])
    by_cat = defaultdict(list)
    for r in rows:
        by_cat[r["category"]].append(r)
    summary = {}
    print(f"index: {idx}\n")
    print(f"{'category':<18}{'n':>3}" + "".join(f"{m:>13}" for m in metrics) + f"{'no_forbidden':>14}")
    for cat, rs in list(by_cat.items()) + [("OVERALL", rows)]:
        summary[cat] = {m: rate(rs, m)[0] for m in metrics}
        clean = [not r["forbidden_found"] for r in rs if "forbidden_found" in r]
        summary[cat]["no_forbidden"] = sum(clean) / len(clean) if clean else None
        cells = "".join(f"{'-' if v is None else f'{v:.2f}':>13}" for v in (summary[cat][m] for m in metrics))
        nf = summary[cat]["no_forbidden"]
        print(f"{cat:<18}{len(rs):>3}{cells}{'-' if nf is None else f'{nf:.2f}':>14}")
    misses = [r["id"] for r in rows if r["hit_at_k"] is False or not r["abstain_ok"]]
    errors = [r["id"] for r in rows if "answer_error" in r]
    print(f"\nretrieval misses: {misses or 'none'}")
    if not answer_question:
        print("answer_question not found (app.recommend.service): answer checks skipped.")
    elif errors:
        print(f"answer_question errors: {errors}")

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"k": a.k, "qa_file": qa_file.name, "index": idx,
                               "answer_checks": bool(answer_question), "summary": summary, "rows": rows},
                              indent=2, default=str), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
