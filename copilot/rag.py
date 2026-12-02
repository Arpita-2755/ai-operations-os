"""Retrieval-augmented generation pipeline (WP-028, AI/ML).

parse (pypdf, per page) -> chunk (~700 chars, 120 overlap, page metadata) -> embed (fastembed BAAI/bge-small-en-v1.5,
384-d, ONNX - no torch) -> pgvector. Retrieval = hybrid: vector cosine top-k + Postgres full-text/trigram top-k, merged
with reciprocal-rank fusion (RRF, k=60). Tenant isolation is enforced by RLS on document_chunks (the session is
tenant-scoped); retrieval never takes a tenant argument from the user or the LLM.
If the embedding model is unavailable (e.g. serverless cold start without the bundled model), retrieval degrades to
keyword-only and reports `mode="keyword"`.
"""

from __future__ import annotations

import io
import os
import re
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from sqlalchemy import text
from sqlalchemy.orm import Session

CHUNK_CHARS = 700
OVERLAP = 120
MODEL = "BAAI/bge-small-en-v1.5"
RRF_K = 60


def extract_pages(content: bytes) -> list[str]:
    reader = PdfReader(io.BytesIO(content))
    return [re.sub(r"[ \t]+", " ", p.extract_text() or "").strip() for p in reader.pages]


def chunk_pages(pages: list[str]) -> list[tuple[int, str]]:
    """Split each page into overlapping chunks, preferring sentence/line boundaries."""
    out: list[tuple[int, str]] = []
    for pno, page in enumerate(pages, start=1):
        txt = page.strip()
        start = 0
        while start < len(txt):
            end = min(len(txt), start + CHUNK_CHARS)
            if end < len(txt):
                cut = max(txt.rfind(". ", start, end), txt.rfind("\n", start, end))
                if cut > start + CHUNK_CHARS // 2:
                    end = cut + 1
            piece = txt[start:end].strip()
            if piece:
                out.append((pno, piece))
            if end >= len(txt):
                break
            start = max(end - OVERLAP, start + 1)
    return out


def _cache_dir() -> str:
    bundled = Path(__file__).resolve().parents[1] / "models" / "fastembed"
    if os.environ.get("FASTEMBED_CACHE"):
        return os.environ["FASTEMBED_CACHE"]
    writable = os.path.join(tempfile.gettempdir(), "fastembed")
    if bundled.exists():
        # Serverless bundles are read-only but the model loader writes lock files: copy once per instance to /tmp.
        if not os.path.isdir(writable):
            import shutil

            shutil.copytree(bundled, writable, dirs_exist_ok=True)
        return writable
    return writable


@lru_cache(maxsize=1)
def _embedder() -> Any:
    from fastembed import TextEmbedding

    return TextEmbedding(MODEL, cache_dir=_cache_dir())


def embed(texts: list[str]) -> list[list[float]] | None:
    try:
        return [list(map(float, v)) for v in _embedder().embed(texts, batch_size=32)]
    except Exception:  # noqa: BLE001 - any failure -> keyword-only retrieval
        return None


def embeddings_available() -> bool:
    return embed(["probe"]) is not None


def index_document(db: Session, tenant_id: Any, document_id: Any, content: bytes) -> int:
    pages = extract_pages(content)
    chunks = chunk_pages(pages)
    vecs = embed([c for _, c in chunks]) if chunks else []
    db.execute(text("DELETE FROM document_chunks WHERE document_id = :d"), {"d": str(document_id)})
    for i, (page, chunk) in enumerate(chunks):
        vec = None if vecs is None else "[" + ",".join(f"{x:.6f}" for x in vecs[i]) + "]"
        db.execute(
            text("""INSERT INTO document_chunks (tenant_id, document_id, chunk_no, page, content, embedding)
                    VALUES (:t, :d, :n, :p, :c, CAST(:e AS vector))"""),
            {"t": str(tenant_id), "d": str(document_id), "n": i, "p": page, "c": chunk, "e": vec},
        )
    return len(chunks)


@dataclass
class Hit:
    chunk_id: int
    document_id: str
    filename: str
    doc_type: str
    page: int | None
    content: str
    score: float
    via: list[str]


def retrieve(db: Session, query: str, k: int = 5) -> tuple[list[Hit], str]:
    """Hybrid retrieval over the caller's tenant (RLS). Returns (hits, mode)."""
    cand: dict[int, dict[str, Any]] = {}
    rank_lists: list[tuple[str, list[int]]] = []
    qv = embed([query])
    mode = "hybrid" if qv else "keyword"
    if qv:
        vec = "[" + ",".join(f"{x:.6f}" for x in qv[0]) + "]"
        rows = db.execute(
            text("""
            SELECT c.id, c.document_id, d.filename, d.doc_type, c.page, c.content,
                   1 - (c.embedding <=> CAST(:v AS vector)) AS sim
            FROM document_chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.embedding IS NOT NULL ORDER BY c.embedding <=> CAST(:v AS vector) LIMIT 20"""),
            {"v": vec},
        ).all()
        rank_lists.append(("vector", [r[0] for r in rows]))
        for r in rows:
            cand[r[0]] = {"row": r}
    words = [w.lower() for w in re.findall(r"[A-Za-z0-9\-]{3,}", query)][:12]
    terms = " | ".join(f"'{w}'" for w in words) or "''"  # quoted lexemes: hyphenated codes are safe
    rows = db.execute(
        text("""
        SELECT c.id, c.document_id, d.filename, d.doc_type, c.page, c.content,
               ts_rank(to_tsvector('english', c.content), to_tsquery('english', :q)) + similarity(c.content, :raw) AS s
        FROM document_chunks c JOIN documents d ON d.id = c.document_id
        WHERE to_tsvector('english', c.content) @@ to_tsquery('english', :q) OR c.content % :raw
        ORDER BY s DESC LIMIT 20"""),
        {"q": terms, "raw": query},
    ).all()
    rank_lists.append(("keyword", [r[0] for r in rows]))
    for r in rows:
        cand.setdefault(r[0], {"row": r})
    fused: dict[int, float] = {}
    via: dict[int, list[str]] = {}
    for name, ids in rank_lists:
        for rank, cid in enumerate(ids):
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
            via.setdefault(cid, []).append(name)
    best = sorted(fused, key=lambda c: -fused[c])[:k]
    hits = []
    for cid in best:
        r = cand[cid]["row"]
        hits.append(Hit(r[0], str(r[1]), r[2], r[3], r[4], r[5], round(fused[cid], 5), via[cid]))
    return hits, mode
