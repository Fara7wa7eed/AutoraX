import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, make_engine
from app.errors import ApiError
from app.models import Document, KnowledgeAsset, WorkflowExecution
from app.rag.documents import _extract, ingest
from app.rag.indexer import ensure_indexed
from app.rag.retriever import search
from app.routers.rag import (ConflictReviewIn, KnowledgeAnswerIn, answer_knowledge,
                             knowledge_document_versions, knowledge_health, review_knowledge_conflict)
from app.routers.twin import DisruptionReviewIn, RunIn, recommend_disruption, review_disruption_recommendation
from fastapi import Response


@pytest.fixture()
def knowledge_db(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{(tmp_path / 'knowledge.db').as_posix()}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "knowledge_dir", str(tmp_path / "knowledge"))
    monkeypatch.setattr(settings, "retrieval_backend", "bm25")
    with Session(engine) as db:
        yield db
    engine.dispose()


def test_text_formats_and_docx_extract_actual_content():
    text = "Supplier delivery policy: notify procurement when a shipment is delayed. Rule SC-14 applies."
    for ext in ("txt", "md", "csv"):
        assert "SC-14" in _extract(f"policy.{ext}", text.encode())
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as docx:
        docx.writestr("word/document.xml", """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body><w:p><w:r><w:t>DOCX supplier policy SC-14</w:t></w:r></w:p></w:body></w:document>""")
    assert "SC-14" in _extract("policy.docx", stream.getvalue())


def test_ingestion_duplicate_update_metadata_and_retrieval(knowledge_db):
    db = knowledge_db
    first = b"Supplier delivery policy: notify procurement when a shipment is delayed. Rule SC-14 applies."
    one = ingest(db, filename="delivery.txt", content=first, category="delivery_policies", source="drive:folder1")
    assert one["status"] == "indexed" and one["chunks"] == 1
    duplicate = ingest(db, filename="delivery.txt", content=first, category="delivery_policies", source="drive:folder1")
    assert duplicate["unchanged"] is True
    second = first + b" Escalate delays to the recovery team."
    two = ingest(db, filename="delivery.txt", content=second, category="recovery_procedures", source="drive:folder1")
    assert two["version"] != one["version"]
    rows = db.scalars(select(Document).where(Document.doc_id == one["doc_id"])).all()
    assert sum(row.active for row in rows) == two["chunks"]
    active = next(row for row in rows if row.active)
    assert active.metadata_json["category"] == "recovery_procedures"
    assert active.metadata_json["provenance"] == "user_upload"
    query = "supplier delivery policy notify procurement shipment delayed recovery team"
    assert search(db, query, category="recovery_procedures")
    assert not search(db, query, category="supplier_policies")
    answer = answer_knowledge(KnowledgeAnswerIn(query=query, category="recovery_procedures"), db)
    assert answer["evidence_status"] != "missing" and answer["citations"][0]["document_name"] == "delivery.txt"
    versions = knowledge_document_versions(one["doc_id"], db)["versions"]
    assert len(versions) == 2 and sum(v["active"] for v in versions) == 1
    asset = db.get(KnowledgeAsset, one["doc_id"])
    assert asset.processing_status == "indexed" and asset.version == two["version"]


def test_failed_replacement_keeps_current_chunks_and_records_failure(knowledge_db):
    db = knowledge_db
    source = "manual:approved-policy"
    current = b"Approved supplier procedure says retain the verified delivery notice and escalate to procurement."
    indexed = ingest(db, filename="approved.txt", content=current, category="supplier_policies", source=source)
    with pytest.raises(ApiError) as failure:
        ingest(db, filename="approved.txt", content=b"\xff", category="supplier_policies", source=source)
    assert failure.value.code == "document_extraction_failed"
    rows = db.scalars(select(Document).where(Document.doc_id == indexed["doc_id"])).all()
    assert len(rows) == 1 and rows[0].active and rows[0].doc_version == indexed["version"]
    assert db.get(KnowledgeAsset, indexed["doc_id"]).processing_status == "failed"


def test_generic_library_does_not_suppress_policy_bootstrap(knowledge_db):
    db = knowledge_db
    ingest(db, filename="supplier.txt", content=b"Supplier logistics policy says contact procurement for all shipping exceptions.",
           category="supplier_policies", source="manual:supplier")
    policy = Path(__file__).resolve().parents[2] / "knowledge" / "late_delivery_policy.md"
    ensure_indexed(db, policy)
    assert db.scalar(select(Document.chunk_id).where(Document.doc_id == "late_delivery_policy")) is not None


def test_potential_policy_conflict_waits_for_human_disposition(knowledge_db):
    db = knowledge_db
    ingest(db, filename="policy-one.txt", content=b"Supplier policy must notify procurement for delivery delays. This is required when late shipments occur.",
           category="supplier_policies", source="manual:policy-one")
    ingest(db, filename="policy-two.txt", content=b"Supplier policy must not notify procurement for delivery delays. This is prohibited when late shipments occur.",
           category="supplier_policies", source="manual:policy-two")
    health = knowledge_health(db)
    assert len(health["potential_conflicts"]) == 1
    conflict = health["potential_conflicts"][0]
    assert conflict["review_status"] == "human_review_required"
    result = review_knowledge_conflict(conflict["conflict_id"],
        ConflictReviewIn(decision="confirmed_conflict", reviewer="planner", reason="source policies disagree"), db)
    assert result["decision"] == "confirmed_conflict"
    assert knowledge_health(db)["potential_conflicts"][0]["reviewer"] == "planner"


def test_knowledge_health_includes_rag_workflow_execution_history(knowledge_db):
    db = knowledge_db
    db.add_all([
        WorkflowExecution(execution_id="n8n:success", workflow="RAG_autorax", status="succeeded",
                          stage="qdrant_indexed"),
        WorkflowExecution(execution_id="n8n:policy", workflow="WF-4 Knowledge ingestion", status="succeeded",
                          stage="policy_reindexed"),
    ])
    db.commit()

    runs = knowledge_health(db)["automation_executions"]
    assert {run["execution_id"] for run in runs} == {"n8n:success", "n8n:policy"}


def test_digital_twin_recommendation_is_evidence_aware_and_requires_review(knowledge_db):
    db = knowledge_db
    result = recommend_disruption(RunIn(scenario_id="CASE-A", n_replications=6), Response(), db)
    assert result["status"] == "pending_review"
    recommendation = result["recommendation"]
    assert recommendation["digital_twin"]["best_simulated_strategy"]
    assert recommendation["requires_human_approval"] is True
    assert recommendation["execution_performed"] is False
    assert recommendation["missing_information"]
    approved = review_disruption_recommendation(result["recommendation_id"],
        DisruptionReviewIn(decision="approved", reviewer="planner", reason="reviewed simulation"), db)
    assert approved["status"] == "approved" and approved["execution_performed"] is False
    with pytest.raises(ApiError) as error:
        review_disruption_recommendation(result["recommendation_id"],
            DisruptionReviewIn(decision="rejected", reviewer="planner", reason="second decision"), db)
    assert error.value.code == "already_reviewed"


def test_rejected_twin_recommendation_does_not_claim_confirmed_strategy(knowledge_db):
    db = knowledge_db
    result = recommend_disruption(RunIn(scenario_id="CASE-A", n_replications=6), Response(), db)
    rejected = review_disruption_recommendation(result["recommendation_id"],
        DisruptionReviewIn(decision="rejected", reviewer="planner", reason="insufficient supplier evidence"), db)
    assert rejected["status"] == "rejected"
    rows = db.scalars(select(Document)).all()
    assert rows is not None
    stored = db.get(__import__("app.models", fromlist=["DisruptionRecommendation"]).DisruptionRecommendation,
                    result["recommendation_id"])
    assert "Confirmed by the planner" not in stored.payload.get("selected_strategy_reason", "")


def test_chunk_splitter_respects_max_size_with_overlap():
    from app.rag.documents import _chunks

    text = "\n\n".join(["Word " * 220, "Paragraph " * 115, "Tail " * 60])
    chunks = _chunks(text, size=1200, overlap=180)
    assert len(chunks) >= 2
    assert all(len(c) <= 1200 for c in chunks)
