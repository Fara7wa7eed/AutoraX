"""(Re)index the policy file into the documents table; idempotent and hash-change aware."""
import hashlib
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Document, utcnow
from .chunker import load_chunks
from .retriever import embed


def reindex(db: Session, path) -> dict:
    path = Path(path)
    chunks = load_chunks(path)
    doc_id, version = chunks[0].doc_id, chunks[0].doc_version
    existing = {d.chunk_id: d for d in db.scalars(select(Document).where(Document.doc_id == doc_id))}
    counts = dict(added=0, updated=0, unchanged=0, removed=0)
    for c in chunks:
        row = existing.pop(c.chunk_id, None)
        fields = dict(doc_id=c.doc_id, doc_version=c.doc_version, block_id=c.block_id, rule_id=c.rule_id,
                      section=c.section, title=c.title, text=c.text, sha256=c.sha256)
        if row is None:
            db.add(Document(chunk_id=c.chunk_id, **fields))
            counts["added"] += 1
        elif row.sha256 != c.sha256 or row.title != c.title or row.section != c.section:
            for k, v in fields.items():
                setattr(row, k, v)
            row.embedding = row.embedding_model = None
            counts["updated"] += 1
        else:
            counts["unchanged"] += 1
    for row in existing.values():
        db.delete(row)
        counts["removed"] += 1
    db.flush()
    if settings.retrieval_backend == "openai":
        stale = [d for d in db.scalars(select(Document).where(Document.doc_id == doc_id))
                 if not d.embedding or d.embedding_model != settings.embedding_model]
        if stale:
            for d, vec in zip(stale, embed([f"{d.title}\n{d.text}" for d in stale])):
                d.embedding, d.embedding_model, d.indexed_at = vec, settings.embedding_model, utcnow()
    db.commit()
    return dict(doc_id=doc_id, doc_version=version, doc_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                **counts, chunks=len(chunks))


def ensure_indexed(db: Session, path) -> None:
    doc_id = load_chunks(path)[0].doc_id
    if db.scalar(select(Document.chunk_id).where(Document.doc_id == doc_id).limit(1)) is None:
        reindex(db, path)
