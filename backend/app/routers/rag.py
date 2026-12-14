"""Policy retrieval API: admin reindex and evidence search over knowledge/late_delivery_policy.md."""
import re
import hashlib
from typing import Literal

import httpx
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..rag import guard, indexer, retriever
from ..rag import documents as document_ingest
from ..rag import approved
from ..models import Document, KnowledgeAsset, KnowledgeConflictReview, WorkflowExecution, utcnow
from ..errors import ApiError
from ..schemas import EvidenceStatus
from ..review_sync import operational_headers
from .operational_reviews import require_operational_admin
from .ops import require_admin

router = APIRouter(prefix="/v1", tags=["rag"])


class KnowledgeQuestion(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


@router.post("/knowledge/n8n-chat")
def n8n_knowledge_chat(body: KnowledgeQuestion, db: Session = Depends(get_db)) -> dict:
    if settings.python_rag_enabled:
        return approved.answer(db, body.message, "operator")
    message = body.message.strip()
    if not message:
        raise ApiError(422, "empty_question", "Enter a question.")
    url = settings.n8n_knowledge_webhook_url.strip()
    if not url:
        raise ApiError(503, "knowledge_workflow_not_configured", "The n8n Knowledge workflow is not connected.")
    try:
        response = httpx.post(url, params={"message": message}, json={"message": message}, timeout=90)
        if response.status_code == 404:
            raise ApiError(503, "knowledge_workflow_inactive", "The n8n ChatBot webhook is inactive. Activate RAG_autorax in n8n to connect it.")
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ApiError(502, "knowledge_workflow_unavailable", "The n8n Knowledge workflow could not answer. Try again shortly.") from exc
    answer = data.get("Response") if isinstance(data, dict) else None
    if not isinstance(answer, str) or not answer.strip():
        raise ApiError(502, "knowledge_answer_missing", "The n8n workflow returned no answer.")
    return {"answer": answer}


@router.post("/knowledge/operations-chat", dependencies=[Depends(require_operational_admin)])
def n8n_operations_chat(body: KnowledgeQuestion, db: Session = Depends(get_db)) -> dict:
    if settings.python_rag_enabled:
        return approved.answer(db, body.message, "operator")
    message = body.message.strip()
    if not message:
        raise ApiError(422, "empty_question", "Enter a question.")
    url = settings.n8n_operational_chat_webhook_url.strip()
    if not url:
        raise ApiError(503, "operational_workflow_unconfigured", "The operational n8n workflow is not connected.")
    try:
        response = httpx.post(url, json={"message": message}, headers=operational_headers(), timeout=90)
        response.raise_for_status()
        data = response.json()
    except (OSError, ValueError, httpx.HTTPError) as exc:
        raise ApiError(502, "operational_workflow_unavailable", "The operational workflow could not answer.") from exc
    answer = data.get("Response") if isinstance(data, dict) else None
    if not isinstance(answer, str) or not answer.strip():
        raise ApiError(502, "operational_answer_missing", "The operational workflow returned no answer.")
    return {"answer": answer}


def policy_path() -> Path:
    return Path(settings.knowledge_dir) / "late_delivery_policy.md"


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    k: int = Field(4, ge=1, le=10)
    category: str | None = Field(None, max_length=64)


class HitOut(BaseModel):
    chunk_id: str
    rule_id: str | None
    block_id: str
    section: str
    title: str
    text: str
    score: float
    doc_version: str


class SearchOut(BaseModel):
    query: str
    hits: list[HitOut]
    evidence_status: EvidenceStatus
    guard_flags: list[str]


class KnowledgeAnswerIn(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    category: str | None = Field(None, max_length=64)
    k: int = Field(4, ge=1, le=10)


Audience = Literal["customer", "operator"]


class PythonRagProbe(BaseModel):
    audience: Audience
    question: str = Field(min_length=1, max_length=2000)
    expected_document_id: str = Field(min_length=1, max_length=160)


@router.post("/knowledge/verify-python", dependencies=[Depends(require_admin)])
def verify_python(body: PythonRagProbe, db: Session = Depends(get_db)) -> dict:
    result = approved.answer(db, body.question, body.audience)
    cited = any(citation["document_id"] == body.expected_document_id for citation in result["citations"])
    return {**result, "expected_document_cited": cited}


class KnowledgeApprovalIn(BaseModel):
    audience: Audience
    version: str = Field(min_length=1,max_length=32)
    approval_ref: str = Field(min_length=1,max_length=120,pattern=r"\S")
    kind: Literal["policy","resolved_case"] = "policy"
    verification_ref: str | None = Field(None,max_length=80)


@router.get("/knowledge/vector-health", dependencies=[Depends(require_admin)])
def vector_health() -> dict:
    collections = [approved.inspect_collection(audience) for audience in ("customer","operator")]
    approved.embed(["AutoraX provider readiness"])
    return {"collections":collections,"embeddings":"verified"}


@router.put("/knowledge/documents/{doc_id}/approval", dependencies=[Depends(require_admin)])
def approve_document(doc_id: str, body: KnowledgeApprovalIn, db: Session = Depends(get_db)) -> dict:
    if body.kind == "resolved_case" and (body.audience != "operator" or not body.verification_ref
                                        or not approved.verified_outcome(db,body.verification_ref)):
        raise ApiError(422,"verified_outcome_required","Resolved cases require a finalized approved review and a real completed outcome.")
    rows = list(db.scalars(select(Document).where(Document.doc_id==doc_id,
                Document.doc_version==body.version,Document.active.is_(True)).with_for_update()))
    if not rows:
        raise ApiError(404,"knowledge_version_missing","No active chunks for that document version.")
    for row in rows:
        previous = row.metadata_json or {}
        if previous.get("vector_status") in ("pending","indexed","revoked") and previous.get("visibility") != body.audience:
            raise ApiError(409,"knowledge_audience_locked","Revoke and drain the previous audience before reassigning.")
        metadata = {**previous,"approval":"approved","visibility":body.audience,"kind":body.kind,
                    "approval_ref":body.approval_ref,"verification_ref":body.verification_ref}
        row.metadata_json = {**metadata,"vector_status":"indexed" if metadata == previous and
                             previous.get("vector_status") == "indexed" else "pending"}
    db.commit()
    return {"doc_id":doc_id,"version":body.version,"chunks":len(rows)}


@router.delete("/knowledge/documents/{doc_id}/approval", dependencies=[Depends(require_admin)])
def revoke_document(doc_id: str, db: Session = Depends(get_db)) -> dict:
    rows = list(db.scalars(select(Document).where(Document.doc_id==doc_id,
        Document.metadata_json["approval"].as_string()=="approved").with_for_update()))
    for row in rows:
        row.metadata_json = {**row.metadata_json,"approval":"revoked","vector_status":"revoked"}
    db.commit()
    return {"revoked":len(rows)}


@router.post("/knowledge/index/{audience}", dependencies=[Depends(require_admin)])
def drain_knowledge(audience: Audience, db: Session = Depends(get_db)) -> dict:
    return approved.drain(db,audience)


class ConflictReviewIn(BaseModel):
    decision: str = Field(pattern="^(confirmed_conflict|not_conflict)$")
    reviewer: str = Field(min_length=1, max_length=120)
    reason: str | None = Field(None, max_length=2000)


def _conflict_id(a: str, b: str) -> str:
    return hashlib.sha256(": ".join(sorted((a, b))).encode()).hexdigest()


def _evidence_excerpt(query: str, hits) -> tuple[str, list[dict]]:
    terms = set(re.findall(r"[a-z0-9]+", query.lower()))
    lines, citations = [], []
    for hit in hits[:3]:
        c = hit.chunk
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", c.text) if len(s.strip()) > 25]
        excerpt = max(sentences, key=lambda s: len(terms & set(re.findall(r"[a-z0-9]+", s.lower()))),
                      default=c.text)[:700]
        rule = c.rule_id or c.block_id
        citation = f"{c.title} · {rule} · v{c.doc_version}"
        lines.append(f"- {citation}: {excerpt}")
        meta = c.metadata or {}
        citations.append({"document_id": c.doc_id, "document_name": meta.get("document_name", c.title),
                          "document_version": c.doc_version, "category": meta.get("category", c.section),
                          "rule_id": c.rule_id, "chunk_id": c.chunk_id,
                          "source": meta.get("source", c.doc_id),
                          "provenance": meta.get("provenance", "policy source")})
    return "\n".join(lines), citations


@router.post("/rag/reindex", dependencies=[Depends(require_admin)])
def reindex(db: Session = Depends(get_db)) -> dict:
    return indexer.reindex(db, policy_path())


@router.post("/rag/search", response_model=SearchOut)
def search(body: SearchIn, db: Session = Depends(get_db)):
    query, flags = guard.sanitize(body.query)
    indexer.ensure_indexed(db, policy_path())
    hits = retriever.search(db, query, body.k, category=body.category) if query else []
    return SearchOut(query=query, guard_flags=flags, evidence_status=retriever.evidence_status(hits), hits=[
        HitOut(chunk_id=h.chunk.chunk_id, rule_id=h.chunk.rule_id, block_id=h.chunk.block_id,
               section=h.chunk.section, title=h.chunk.title, text=h.chunk.text, score=h.score,
               doc_version=h.chunk.doc_version) for h in hits])


@router.post("/knowledge/answer")
def answer_knowledge(body: KnowledgeAnswerIn, db: Session = Depends(get_db)) -> dict:
    """Evidence-only supply-chain lookup; returns cited excerpts and abstains when retrieval finds no evidence."""
    if settings.python_rag_enabled:
        return approved.answer(db,body.query,"operator")
    query, flags = guard.sanitize(body.query)
    if policy_path().is_file():
        indexer.ensure_indexed(db, policy_path())
    hits = retriever.search(db, query, body.k, category=body.category) if query else []
    if not hits:
        return {"query": query, "answer": "The information is unavailable in the indexed knowledge base.",
                "evidence_status": "missing", "citations": [], "sources": [], "assumptions": [],
                "guard_flags": flags}
    answer, citations = _evidence_excerpt(query, hits)
    return {"query": query, "answer": answer, "evidence_status": retriever.evidence_status(hits),
            "citations": citations, "sources": citations, "assumptions": [], "guard_flags": flags}


@router.get("/knowledge/documents")
def list_knowledge_documents(db: Session = Depends(get_db)) -> dict:
    assets = db.scalars(select(KnowledgeAsset).order_by(KnowledgeAsset.last_modified.desc())).all()
    return {"documents": [{"doc_id": a.doc_id, "document_name": a.document_name,
            "document_type": a.document_type, "category": a.category, "version": a.version,
            "source": a.source, "sha256": a.sha256, "provenance": a.provenance,
            "processing_status": a.processing_status, "error": a.error,
            "last_modified": a.last_modified, "chunks": db.scalar(select(func.count())
                .select_from(Document).where(Document.doc_id == a.doc_id, Document.active.is_(True))) or 0}
            for a in assets]}


@router.get("/knowledge/documents/{doc_id}/versions")
def knowledge_document_versions(doc_id: str, db: Session = Depends(get_db)) -> dict:
    if db.get(KnowledgeAsset, doc_id) is None:
        raise ApiError(404, "document_not_found", "Knowledge document not found")
    rows = db.scalars(select(Document).where(Document.doc_id == doc_id).order_by(Document.indexed_at.desc())).all()
    versions: dict[str, dict] = {}
    for row in rows:
        version = versions.setdefault(row.doc_version, {"version": row.doc_version, "active": row.active,
            "chunks": 0, "indexed_at": row.indexed_at, "sha256": row.metadata_json.get("document_sha256")})
        version["chunks"] += 1
    return {"doc_id": doc_id, "versions": list(versions.values())}


@router.get("/knowledge/health")
def knowledge_health(db: Session = Depends(get_db)) -> dict:
    assets = db.scalars(select(KnowledgeAsset).order_by(KnowledgeAsset.last_modified.desc())).all()
    executions = db.scalars(select(WorkflowExecution).where(WorkflowExecution.workflow.in_(["WF-4 Knowledge ingestion", "RAG_autorax"]))
                            .order_by(WorkflowExecution.started_at.desc()).limit(20)).all()
    grouped: dict[str, dict] = {}
    for row in db.scalars(select(Document).where(Document.active.is_(True))).all():
        bucket = grouped.setdefault(row.doc_id, {"document_id": row.doc_id, "document_name": row.title,
            "category": row.section, "text": []})
        bucket["text"].append(row.text)
    candidates = []
    docs = list(grouped.values())[:200]
    stop = {"must", "shall", "policy", "procedure", "this", "that", "with", "from", "when", "where", "will"}
    prepared = []
    for doc in docs:
        joined = " ".join(doc["text"])
        prepared.append((doc, set(re.findall(r"[a-z0-9]+", joined.lower())) - stop,
                         bool(re.search(r"\b(not|never|cannot|prohibited|mustn.t)\b", joined, re.I))))
    for i, (a, ta, na) in enumerate(prepared):
        for b, tb, nb in prepared[i + 1:]:
            if a["category"] != b["category"] or na == nb:
                continue
            denom = len(ta | tb)
            overlap = len(ta & tb) / denom if denom else 0
            if overlap >= 0.25:
                candidates.append({"conflict_id": _conflict_id(a["document_id"], b["document_id"]),
                    "document_ids": [a["document_id"], b["document_id"]],
                    "document_names": [a["document_name"], b["document_name"]], "category": a["category"],
                    "similarity": round(overlap, 3), "review_status": "human_review_required"})
    reviews = {r.conflict_id: r for r in db.scalars(select(KnowledgeConflictReview)).all()}
    for candidate in candidates:
        row = reviews.get(candidate["conflict_id"])
        if row:
            candidate.update(review_status=row.decision, reviewer=row.reviewer, reason=row.reason,
                             reviewed_at=row.reviewed_at)
    counts = {status: sum(a.processing_status == status for a in assets)
              for status in ("indexed", "failed", "archived")}
    return {"documents": len(assets), "active_chunks": db.scalar(select(func.count()).select_from(Document).where(
                Document.active.is_(True))) or 0,
            "by_status": counts,
            "by_category": {category: sum(a.category == category and a.processing_status == "indexed" for a in assets)
                            for category in document_ingest.CATEGORIES},
            "failed_documents": [{"doc_id": a.doc_id, "document_name": a.document_name, "category": a.category,
                                  "error": a.error, "last_modified": a.last_modified}
                                 for a in assets if a.processing_status == "failed"],
            "automation_executions": [{"execution_id": e.execution_id, "workflow": e.workflow, "status": e.status, "stage": e.stage,
                "error_code": e.error_code, "started_at": e.started_at, "finished_at": e.finished_at} for e in executions],
            "potential_conflicts": candidates, "conflict_scan_limit": 200,
            "conflict_note": "Similarity and negation only identify candidates; a person must review source text."}


@router.post("/knowledge/conflicts/{conflict_id}/review", dependencies=[Depends(require_admin)])
def review_knowledge_conflict(conflict_id: str, body: ConflictReviewIn, db: Session = Depends(get_db)) -> dict:
    row = db.get(KnowledgeConflictReview, conflict_id)
    if row is None:
        # Validate that this candidate still exists before creating a review record.
        health = knowledge_health(db)
        candidate = next((c for c in health["potential_conflicts"] if c["conflict_id"] == conflict_id), None)
        if candidate is None:
            raise ApiError(404, "conflict_candidate_not_found", "Potential conflict candidate no longer exists")
        row = KnowledgeConflictReview(conflict_id=conflict_id, doc_id_a=candidate["document_ids"][0],
            doc_id_b=candidate["document_ids"][1], decision=body.decision, reviewer=body.reviewer.strip(),
            reason=body.reason, reviewed_at=utcnow())
        db.add(row)
    else:
        row.decision, row.reviewer, row.reason, row.reviewed_at = body.decision, body.reviewer.strip(), body.reason, utcnow()
    db.commit()
    return {"conflict_id": row.conflict_id, "decision": row.decision, "reviewer": row.reviewer,
            "reason": row.reason, "reviewed_at": row.reviewed_at}


@router.post("/knowledge/documents/upload", dependencies=[Depends(require_admin)])
async def upload_knowledge_document(request: Request, filename: str = Query(..., min_length=1, max_length=255),
                                    category: str = Query("unclassified", max_length=64),
                                    source: str = Query("manual_upload", max_length=255),
                                    db: Session = Depends(get_db)) -> dict:
    content = await request.body()
    if len(content) > document_ingest.MAX_BYTES:
        raise ApiError(413, "invalid_document_size", "Document must be at most 20 MB")
    return document_ingest.ingest(db, filename=filename, content=content, category=category, source=source)


@router.delete("/knowledge/documents/{doc_id}", dependencies=[Depends(require_admin)])
def archive_knowledge_document(doc_id: str, db: Session = Depends(get_db)) -> dict:
    asset = db.get(KnowledgeAsset, doc_id)
    if asset is None:
        raise ApiError(404, "document_not_found", "Knowledge document not found")
    # Preserve provenance and hide the archived chunks as soon as the transaction commits.
    for row in db.scalars(select(Document).where(Document.doc_id == doc_id).with_for_update()):
        row.active = False
        metadata = row.metadata_json or {}
        if metadata.get("approval") == "approved":
            row.metadata_json = {**metadata, "approval": "revoked", "vector_status": "revoked"}
    asset.processing_status = "archived"
    asset.last_modified = utcnow()
    db.commit()
    return {"doc_id": doc_id, "processing_status": "archived"}


@router.post("/knowledge/documents/{doc_id}/restore", dependencies=[Depends(require_admin)])
def restore_knowledge_document(doc_id: str, db: Session = Depends(get_db)) -> dict:
    asset = db.get(KnowledgeAsset, doc_id)
    if asset is None:
        raise ApiError(404, "document_not_found", "Knowledge document not found")
    rows = db.scalars(select(Document).where(Document.doc_id == doc_id,
                                              Document.doc_version == asset.version)).all()
    if not rows:
        raise ApiError(409, "document_not_indexed", "This document version has no indexed chunks")
    for row in rows:
        row.active = True
    asset.processing_status, asset.error, asset.last_modified = "indexed", None, utcnow()
    db.commit()
    return {"doc_id": doc_id, "processing_status": "indexed"}
