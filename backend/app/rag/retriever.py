"""Policy retrieval: pure-Python BM25 (default) or OpenAI embeddings; abstains ([]) when nothing is relevant."""
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal

import httpx
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..errors import ApiError
from ..models import Document
from .chunker import Chunk

K1, B = 1.5, 0.75
MIN_SCORE = 1.0        # absolute BM25 floor for the top hit
MIN_COVERAGE = 0.35    # share of the query's idf mass the top hit must match
REL_CUTOFF = 0.25      # keep hits scoring >= this share of the top hit
MIN_COSINE = 0.25      # embeddings backend floor

_STOP = frozenset("""a an and are as at be been but by can could do does did for from has have how i if in into is it
its me my of on or our should so than that the their them then there these they this to us was we were what when where
which who why will with would you your about any all also may must not no only per
am just really actually basically someone something anything way lot see want get got going now right here out
one ones those thing things say tell please like very much some""".split())  # generic + conversational filler
# Generic supply-chain / plain-English synonyms folded onto one stem (applied to queries and chunks alike).
_SYN = {"packag": "shipment", "parcel": "shipment", "disclaimer": "disclosur", "chanc": "probability",
        "percentag": "probability", "likelihood": "probability", "cutoff": "threshold", "warehous": "inventory",
        "stock": "inventory", "arriv": "deliver", "arrival": "deliver", "eta": "deliver",
        "down": "unavailabl", "outag": "unavailabl", "offlin": "unavailabl"}
MIN_TERMS = 2          # ...or the top hit must match at least this many distinct query terms
_TOKEN = re.compile(r"ld\s*-\s*\d+|[^\W_]+")
_RULE_REF = re.compile(r"\bld\s*-?\s*(\d{1,2})\b", re.I)


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


def _stem(t: str) -> str:
    """Light suffix stripping (plural, -ing, -ed, final e) applied identically to queries and chunks."""
    if t.startswith("ld-") or t.isdigit():
        return t
    if len(t) <= 3:
        return _SYN.get(t, t)  # e.g. eta -> deliver
    if t.endswith("ies"):
        return t[:-3] + "y"
    if t.endswith("ing") and len(t) > 5:
        t = t[:-3]
    elif t.endswith("ed") and len(t) > 4:
        t = t[:-2]
    elif t.endswith("s") and not t.endswith(("ss", "us", "is")):
        t = t[:-1]
    t = t[:-1] if t.endswith("e") and len(t) > 4 else t
    if len(t) > 4 and t[-1] == t[-2] and t[-1] not in "lsz":  # flagg -> flag, shipp -> ship
        t = t[:-1]
    return _SYN.get(t, t)


def tokenize(text: str) -> list[str]:
    return [_stem(re.sub(r"\s", "", t)) for t in _TOKEN.findall(text.lower())
            if t not in _STOP and (len(t) > 1 or t.isdigit())]


def _to_chunk(d: Document) -> Chunk:
    return Chunk(d.chunk_id, d.doc_id, d.doc_version, d.block_id, d.rule_id, d.section, d.title, d.text, d.sha256,
                 d.metadata_json or {})


def _rule_refs(query: str) -> list[str]:
    return list(dict.fromkeys(f"LD-{int(n)}" for n in _RULE_REF.findall(query)))


def _bm25(docs: list[Document], query: str, *, min_score: float = MIN_SCORE) -> list[tuple[Document, float]]:
    q = tokenize(query)
    if not q or not docs:
        return []
    toks = [tokenize(f"{d.title} {d.title} {d.text}") for d in docs]  # title counted twice (boost)
    n, avgdl = len(docs), max(1, sum(map(len, toks)) / len(docs))
    df = Counter(t for ts in toks for t in set(ts))
    idf = {t: math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5)) for t in set(q)}
    total_idf = sum(idf.values())  # distinct terms, like `matched` (folded synonyms must not dilute coverage)
    scored = []
    for d, ts in zip(docs, toks):
        tf = Counter(ts)
        s = sum(idf[t] * tf[t] * (K1 + 1) / (tf[t] + K1 * (1 - B + B * len(ts) / avgdl)) for t in q if t in tf)
        matched = {t for t in q if t in tf}
        scored.append((d, s, sum(idf[t] for t in matched) / total_idf, len(matched)))
    scored.sort(key=lambda x: -x[1])
    top, top_cov, top_terms = scored[0][1:]
    if top < min_score or (top_cov < MIN_COVERAGE and top_terms < MIN_TERMS):
        return []
    return [(d, s) for d, s, *_ in scored if s >= REL_CUTOFF * top]


def _http_client() -> httpx.Client:  # patched in tests
    return httpx.Client(timeout=settings.llm_timeout_s)


def embed(texts: list[str]) -> list[list[float]]:
    if not settings.openai_api_key:
        raise ApiError(503, "embeddings_unavailable", "retrieval_backend=openai needs OPENAI_API_KEY")
    try:
        with _http_client() as c:
            r = c.post(f"{settings.openai_base_url.rstrip('/')}/embeddings",
                       headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                       json={"model": settings.embedding_model, "input": texts})
            r.raise_for_status()
            data = sorted(r.json()["data"], key=lambda x: x["index"])
    except (httpx.HTTPError, KeyError, ValueError) as e:
        raise ApiError(503, "embeddings_unavailable", "embedding request failed", {"reason": type(e).__name__})
    return [x["embedding"] for x in data]


def _cosine(docs: list[Document], query: str) -> list[tuple[Document, float]]:
    docs = [d for d in docs if d.embedding and d.embedding_model == settings.embedding_model]
    if not docs:
        raise ApiError(503, "embeddings_unavailable", "index has no embeddings for this model; run /v1/rag/reindex")
    m = np.asarray([d.embedding for d in docs], dtype=float)
    qv = np.asarray(embed([query])[0], dtype=float)
    sims = m @ qv / (np.linalg.norm(m, axis=1) * np.linalg.norm(qv) + 1e-12)
    return sorted(((d, float(s)) for d, s in zip(docs, sims) if s >= MIN_COSINE), key=lambda x: -x[1])


def search(db: Session, query: str, k: int = 4, category: str | None = None,
           doc_id: str | None = None) -> list[Hit]:
    stmt = select(Document).where(Document.active.is_(True))
    if category:
        stmt = stmt.where(Document.section == category)
    if doc_id:
        stmt = stmt.where(Document.doc_id == doc_id)
    docs = db.scalars(stmt).all()
    refs = _rule_refs(query)
    ranked = _cosine(docs, query) if settings.retrieval_backend == "openai" else _bm25(docs, query)
    if refs:  # exact rule-id mentions always rank first, in the order mentioned
        top = max((s for _, s in ranked), default=1.0)
        by_rule = {d.rule_id: d for d in docs if d.rule_id}
        pinned = [(by_rule[r], top + len(refs) - i) for i, r in enumerate(refs) if r in by_rule]
        ids = {d.chunk_id for d, _ in pinned}
        ranked = pinned + [(d, s) for d, s in ranked if d.chunk_id not in ids]
    return [Hit(_to_chunk(d), round(s, 4)) for d, s in ranked[:k]]


def evidence_status(hits: list[Hit], required_rule_ids: set[str] = frozenset()
                    ) -> Literal["sufficient", "partial", "missing", "conflicting"]:
    if not hits:
        return "missing"
    versions: dict[str, set[str]] = {}
    for h in hits:  # same block from two policy versions -> conflicting
        versions.setdefault(f"{h.chunk.doc_id}:{h.chunk.block_id}", set()).add(h.chunk.doc_version)
    if any(len(v) > 1 for v in versions.values()):
        return "conflicting"
    if set(required_rule_ids) - {h.chunk.rule_id for h in hits}:
        return "partial"
    return "sufficient"


def get_rules(db: Session, rule_ids: list[str]) -> list[Chunk]:
    rows = {d.rule_id: d for d in db.scalars(select(Document).where(
        Document.rule_id.in_(rule_ids), Document.active.is_(True)))}
    return [_to_chunk(rows[r]) for r in rule_ids if r in rows]
