"""Safe, content-addressed ingestion for uploaded supply-chain documents."""
import hashlib
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..errors import ApiError
from ..models import Document, KnowledgeAsset, utcnow
from .retriever import embed

SUPPORTED = {".pdf", ".docx", ".txt", ".csv", ".md"}
MAX_BYTES = 20 * 1024 * 1024
CATEGORIES = {"supplier_policies", "procurement_procedures", "delivery_policies", "inventory_procedures",
              "transportation_procedures", "disruption_reports", "recovery_procedures",
              "historical_operational_reports", "unclassified"}


def _extract(filename: str, content: bytes) -> str:
    ext = Path(filename).suffix.lower()
    try:
        if ext in {".txt", ".md", ".csv"}:
            value = content.decode("utf-8-sig")
        elif ext == ".docx":
            with zipfile.ZipFile(__import__("io").BytesIO(content)) as zf:
                root = ElementTree.fromstring(zf.read("word/document.xml"))
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            value = "\n".join("".join(t.text or "" for t in p.findall(".//w:t", ns))
                               for p in root.findall(".//w:p", ns))
        else:
            try:
                from pypdf import PdfReader
                import io
                value = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages)
            except ImportError as exc:
                raise ApiError(503, "pdf_extractor_unavailable", "Install pypdf to ingest PDF documents") from exc
            except Exception as exc:
                raise ApiError(422, "document_extraction_failed", "The PDF could not be read") from exc
    except (UnicodeDecodeError, zipfile.BadZipFile, KeyError, ElementTree.ParseError, ValueError) as exc:
        raise ApiError(422, "document_extraction_failed", "The document could not be read") from exc
    value = value.replace("\x00", "").strip()
    if len(value) < 20:
        raise ApiError(422, "document_text_empty", "No usable text was extracted from the document")
    return value


def _chunks(text: str, size: int = 1200, overlap: int = 180) -> list[str]:
    # Prefer paragraph boundaries, then hard-split oversized paragraphs.
    paras = re.split(r"\n\s*\n", text)
    out: list[str] = []
    current = ""
    overlap = min(overlap, max(0, size // 2))
    for para in paras:
        para = para.strip()
        while len(para) > size:
            if current:
                out.append(current)
                current = ""
            out.append(para[:size])
            para = para[size - overlap:]
        if not para:
            continue
        if current and len(current) + len(para) + 1 > size:
            out.append(current)
            tail = current[-overlap:] if overlap else ""
            if tail and len(tail) + 1 + len(para) <= size:
                current = (tail + " " + para).strip()
            else:
                current = para
        else:
            current = (current + "\n" + para).strip()
    if current:
        out.append(current)
    return out


def ingest(db: Session, *, filename: str, content: bytes, category: str, source: str,
           provenance: str = "user_upload") -> dict:
    safe_name = Path(filename.replace("\\", "/")).name
    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED:
        raise ApiError(415, "unsupported_document_type", "Supported formats are PDF, DOCX, TXT, CSV and Markdown")
    if not content or len(content) > MAX_BYTES:
        raise ApiError(413 if content else 422, "invalid_document_size", "Document must be between 1 byte and 20 MB")
    if category not in CATEGORIES:
        raise ApiError(422, "invalid_document_category", "Unsupported knowledge category")
    checksum = hashlib.sha256(content).hexdigest()
    identity = source.casefold() if source.startswith("google_drive:") else f"{source.casefold()}:{safe_name.casefold()}"
    doc_id = "kb_" + hashlib.sha256(identity.encode()).hexdigest()[:24]
    old = db.get(KnowledgeAsset, doc_id)
    if old and old.sha256 == checksum and old.processing_status in {"indexed", "archived"}:
        return {"doc_id": doc_id, "version": old.version, "status": old.processing_status, "unchanged": True,
                "chunks": db.scalar(select(func.count()).select_from(Document).where(
                    Document.doc_id == doc_id, Document.active.is_(True)))}
    version = checksum[:12]
    try:
        text = _extract(safe_name, content)
        blocks = _chunks(text)
        # Prepare embeddings before mutating the active version so failures preserve approved/current content.
        vectors = embed([f"{safe_name}\n{block}" for block in blocks]) if (settings.retrieval_backend == "openai" and not settings.autorax_isolated_schema) else [None] * len(blocks)
    except ApiError as exc:
        now = utcnow()
        if old:
            old.processing_status, old.error, old.last_modified = "failed", exc.code, now
        else:
            db.add(KnowledgeAsset(doc_id=doc_id, document_name=safe_name, document_type=ext.lstrip("."),
                                  category=category, version=version, source=source[:255], sha256=checksum,
                                  path="", provenance=provenance, processing_status="failed", error=exc.code,
                                  created_at=now, last_modified=now))
        db.commit()
        raise
    # Hosted ingestion stores normalized text in PostgreSQL without retaining the upload.
    dest = temp = None
    if not settings.autorax_isolated_schema:
        store = Path(settings.managed_knowledge_dir) if settings.managed_knowledge_dir else Path(settings.knowledge_dir) / "managed"
        store.mkdir(parents=True, exist_ok=True)
        dest = store / f"{doc_id}-{version}{ext}"
        temp = dest.with_suffix(dest.suffix + ".tmp")
    try:
        if temp is not None:
            temp.write_bytes(content)
            temp.replace(dest)
        now = utcnow()
        for row in db.scalars(select(Document).where(Document.doc_id == doc_id, Document.active.is_(True))):
            row.active = False
            if (row.metadata_json or {}).get("approval") == "approved":
                row.metadata_json = {**row.metadata_json, "approval":"revoked","vector_status":"revoked"}
        for i, (block, vector) in enumerate(zip(blocks, vectors)):
            chunk_id = f"{doc_id}:{version}:{i:05d}"
            db.add(Document(chunk_id=chunk_id, doc_id=doc_id, doc_version=version, block_id=f"C{i+1}",
                            rule_id=None, section=category, title=safe_name, text=block,
                            sha256=hashlib.sha256(block.encode()).hexdigest(), embedding=vector,
                            embedding_model=settings.embedding_model if vector else None, indexed_at=now,
                            metadata_json={"document_id": doc_id, "document_name": safe_name,
                                           "document_type": ext.lstrip("."), "category": category,
                                           "version": version, "source": source, "upload_date": now.isoformat(),
                                           "last_modified": now.isoformat(), "provenance": provenance,
                                           "processing_status": "indexed", "document_sha256": checksum}, active=True))
        if old:
            old.document_name, old.document_type, old.category = safe_name, ext.lstrip("."), category
            old.version, old.source, old.sha256, old.path = version, source[:255], checksum, (str(dest) if dest is not None else "")
            old.provenance, old.processing_status, old.error, old.last_modified = provenance, "indexed", None, now
        else:
            db.add(KnowledgeAsset(doc_id=doc_id, document_name=safe_name, document_type=ext.lstrip("."),
                                  category=category, version=version, source=source[:255], sha256=checksum,
                                  path=(str(dest) if dest is not None else ""), provenance=provenance, processing_status="indexed",
                                  created_at=now, last_modified=now))
        db.commit()
    except Exception:
        db.rollback()
        if temp is not None:
            temp.unlink(missing_ok=True)
        raise
    return {"doc_id": doc_id, "version": version, "status": "indexed", "unchanged": False,
            "chunks": len(blocks), "sha256": checksum}

