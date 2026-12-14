from unittest.mock import Mock

import pytest

from app.db import SessionLocal
from app.errors import ApiError
from app.models import Document
from app.rag import approved


def test_durable_index_citations_and_audience(client, monkeypatch):
    admin = {"X-Admin-Token": "test-admin"}
    with SessionLocal() as db:
        db.add(Document(chunk_id="policy-1", doc_id="test-policy", doc_version="1",
                        block_id="1", section="policy", title="Synthetic policy",
                        text="Synthetic delivery is on Tuesday.", sha256="a" * 64))
        db.commit()
    assert client.put("/v1/knowledge/documents/test-policy/approval", headers=admin, json={
        "audience": "customer", "version": "1", "approval_ref": "synthetic-review",
    }).status_code == 200
    monkeypatch.setattr(approved, "inspect_collection", Mock())
    embed = Mock(return_value=[[0.0] * approved.DIMENSIONS])
    monkeypatch.setattr(approved, "embed", embed)
    points = []

    def vector_api(method, audience, path, body):
        if method == "PUT":
            points.extend(body["points"])
        return {"result": {"points": points}}

    monkeypatch.setattr(approved, "qdrant", vector_api)
    monkeypatch.setattr(approved, "openai", Mock(return_value={
        "choices": [{"message": {"content": "Tuesday [K1]"}}],
    }))
    with SessionLocal() as db:
        assert approved.drain_pending(db) == {"indexed": 1, "deleted": 0}
    with SessionLocal() as db:
        embed.reset_mock()
        assert approved.drain(db, "customer") == {"indexed": 0, "deleted": 0}
        embed.assert_not_called()
        assert not approved.retrieve(db, "When?", "operator")
    probe = client.post("/v1/knowledge/verify-python", headers=admin, json={
        "audience": "customer", "question": "When?", "expected_document_id": "test-policy",
    })
    assert probe.json()["expected_document_cited"] is True
    assert client.delete("/v1/knowledge/documents/test-policy/approval", headers=admin).status_code == 200
    with SessionLocal() as db:
        assert not approved.retrieve(db, "When?", "customer")
        assert approved.drain_pending(db) == {"indexed": 0, "deleted": 1}


def test_provider_shape_failure(monkeypatch):
    monkeypatch.setattr(approved, "openai", Mock(return_value={
        "data": [{"index": 0, "embedding": [0.1]}],
    }))
    with pytest.raises(ApiError):
        approved.embed(["What is the policy?"])


@pytest.mark.parametrize("question", ["What is the policy?", "ما هي سياسة الشحن؟"])
def test_absent_knowledge_avoids_generation(client, monkeypatch, question):
    monkeypatch.setattr(approved, "retrieve", Mock(return_value=[]))
    provider = Mock()
    monkeypatch.setattr(approved, "openai", provider)
    with SessionLocal() as db:
        assert approved.answer(db, question, "customer")["citations"] == []
    provider.assert_not_called()
