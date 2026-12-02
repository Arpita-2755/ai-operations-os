"""Document Intelligence (Module M7): secure PDF upload, field extraction, RAG indexing and search."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.deps import require, tenant_db
from app.models import Document, DocumentChunk
from app.rbac import Perm
from app.security import Principal

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentOut(BaseModel):
    id: uuid.UUID
    filename: str
    doc_type: str
    size_bytes: int
    pages: int | None
    extraction_status: str
    extraction_method: str | None
    extracted: dict[str, Any] | None
    created_at: datetime
    chunks: int = 0


def ingest_pdf(
    db: Session, principal: Principal, filename: str, content: bytes, prefer_llm: bool
) -> Document:
    """Shared by the API and the seeding script."""
    from copilot.extract import classify, extract
    from copilot.rag import extract_pages, index_document

    sha = hashlib.sha256(content).hexdigest()
    existing = db.execute(select(Document).where(Document.sha256 == sha)).scalar()
    if existing:
        return existing
    pages = extract_pages(content)
    body = "\n".join(pages)
    ex = extract(body, prefer_llm=prefer_llm)
    doc = Document(
        tenant_id=principal.tenant_id,
        filename=filename[:255],
        doc_type=classify(body),
        sha256=sha,
        size_bytes=len(content),
        pages=len(pages),
        extracted=ex.get("fields"),
        extraction_status=ex["status"],
        extraction_method=ex.get("method"),
        content=content,
        uploaded_by=principal.user_id,
    )
    db.add(doc)
    db.flush()
    index_document(db, principal.tenant_id, doc.id, content)
    return doc


@router.post("", response_model=DocumentOut, status_code=201)
async def upload(
    request: Request,
    file: UploadFile = File(...),
    use_llm: bool = Query(False, description="extract fields with the LLM (falls back to rules)"),
    principal: Principal = Depends(require(Perm.MANAGE_DOCUMENTS)),
    db: Session = Depends(tenant_db),
) -> DocumentOut:
    limit = get_settings().max_document_mb * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, f"PDF larger than {get_settings().max_document_mb} MB")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(415, "Only PDF documents are accepted (content is not a PDF)")
    try:
        doc = ingest_pdf(db, principal, file.filename or "document.pdf", content, use_llm)
    except Exception as exc:
        raise HTTPException(422, f"Could not read this PDF ({type(exc).__name__})") from exc
    audit(
        db,
        principal,
        "document.upload",
        entity_type="document",
        entity_id=str(doc.id),
        request=request,
        details={"filename": doc.filename, "doc_type": doc.doc_type, "extraction": doc.extraction_status},
    )
    n = db.execute(
        select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == doc.id)
    ).scalar()
    return DocumentOut.model_validate(doc, from_attributes=True).model_copy(update={"chunks": n})


@router.get("", response_model=list[DocumentOut], dependencies=[Depends(require(Perm.VIEW_DOCUMENTS))])
def list_documents(
    doc_type: str | None = None, limit: int = Query(300, le=1000), db: Session = Depends(tenant_db)
) -> list[DocumentOut]:
    q = select(Document).order_by(Document.created_at.desc(), Document.filename).limit(limit)
    if doc_type:
        q = q.where(Document.doc_type == doc_type)
    counts = dict(db.execute(text("SELECT document_id, count(*) FROM document_chunks GROUP BY 1")).all())
    return [
        DocumentOut.model_validate(d, from_attributes=True).model_copy(update={"chunks": counts.get(d.id, 0)})
        for d in db.execute(q).scalars()
    ]


@router.get("/search", dependencies=[Depends(require(Perm.VIEW_DOCUMENTS))])
def search(
    q: str = Query(min_length=2, max_length=300),
    k: int = Query(5, ge=1, le=10),
    db: Session = Depends(tenant_db),
) -> dict[str, Any]:
    from copilot.rag import retrieve

    hits, mode = retrieve(db, q, k)
    return {"mode": mode, "hits": [h.__dict__ for h in hits]}


@router.get("/{doc_id}/download", dependencies=[Depends(require(Perm.VIEW_DOCUMENTS))])
def download(doc_id: uuid.UUID, db: Session = Depends(tenant_db)) -> Response:
    doc = db.get(Document, doc_id)
    if doc is None or doc.content is None:
        raise HTTPException(404, "Document not found")
    safe = "".join(ch for ch in doc.filename if ch.isalnum() or ch in "._-") or "document.pdf"
    return Response(
        doc.content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe}"'},
    )
