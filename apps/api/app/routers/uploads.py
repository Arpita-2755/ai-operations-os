"""Business Data Hub (Module M1 / Outcome O1): secure CSV/Excel upload -> mapping wizard -> validation -> load."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.deps import require, tenant_db
from app.models import RejectedRow, Upload
from app.rbac import Perm
from app.security import Principal

router = APIRouter(prefix="/uploads", tags=["uploads"])
ALLOWED = (".csv", ".tsv", ".txt", ".xlsx")


class UploadOut(BaseModel):
    id: uuid.UUID
    filename: str
    entity: str
    status: str
    size_bytes: int
    detected_columns: list[Any] | None
    mapping: dict[str, Any] | None
    rows_in: int | None
    rows_accepted: int | None
    rows_rejected: int | None
    dq_score: float | None
    report: dict[str, Any] | None
    created_at: datetime


class PreviewOut(UploadOut):
    suggestion: dict[str, Any]
    sample: list[dict[str, Any]]
    fields: list[dict[str, Any]]


def _fields(entity: str) -> list[dict[str, Any]]:
    from data.pipeline.schemas import ENTITIES

    return [
        {"name": f.name, "type": f.type, "required": f.required, "synonyms": list(f.synonyms[:4])}
        for f in ENTITIES[entity].fields
    ]


@router.post("", response_model=PreviewOut, status_code=201)
async def preview(
    request: Request,
    file: UploadFile = File(...),
    entity: str | None = Form(None),
    principal: Principal = Depends(require(Perm.UPLOAD_DATA)),
    db: Session = Depends(tenant_db),
) -> PreviewOut:
    from data.pipeline.mapping import FileFormatError, read_table, suggest_mapping
    from data.pipeline.schemas import ENTITIES

    name = (file.filename or "upload.csv").lower()
    if not name.endswith(ALLOWED):
        raise HTTPException(415, "Upload a .csv, .tsv or .xlsx file")
    if entity is not None and entity not in ENTITIES:
        raise HTTPException(422, f"Unknown entity '{entity}'")
    limit = get_settings().max_upload_mb * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, f"File larger than {get_settings().max_upload_mb} MB")
    try:
        df = read_table(content, name)
    except FileFormatError as exc:
        raise HTTPException(422, str(exc)) from exc
    if df.empty:
        raise HTTPException(422, "The file has no data rows")
    sug = suggest_mapping(df, entity)
    up = Upload(
        tenant_id=principal.tenant_id,
        filename=(file.filename or name)[:255],
        entity=sug.entity,
        sha256=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
        status="uploaded",
        detected_columns=list(df.columns),
        mapping=sug.mapping,
        rows_in=len(df),
        content=content,
        created_by=principal.user_id,
    )
    db.add(up)
    db.flush()
    audit(
        db,
        principal,
        "upload.preview",
        entity_type="upload",
        entity_id=str(up.id),
        request=request,
        details={"filename": up.filename, "entity": up.entity, "rows": len(df)},
    )
    out = UploadOut.model_validate(up, from_attributes=True)
    return PreviewOut(
        **out.model_dump(),
        suggestion={
            "entity": sug.entity,
            "mapping": sug.mapping,
            "confidence": sug.confidence,
            "missing_required": sug.missing_required,
            "unmapped_columns": sug.unmapped_columns,
            "entity_scores": sug.entity_scores,
        },
        sample=df.head(8).to_dict(orient="records"),
        fields=_fields(sug.entity),
    )


class ConfirmIn(BaseModel):
    entity: str
    mapping: dict[str, str]


@router.post("/{upload_id}/confirm", response_model=UploadOut)
def confirm(
    upload_id: uuid.UUID,
    body: ConfirmIn,
    request: Request,
    principal: Principal = Depends(require(Perm.UPLOAD_DATA)),
    db: Session = Depends(tenant_db),
) -> UploadOut:
    from data.pipeline.ingest import ingest_bytes
    from data.pipeline.schemas import ENTITIES

    up = db.get(Upload, upload_id)
    if up is None or up.content is None:
        raise HTTPException(404, "Upload not found")
    if up.status == "processed":
        raise HTTPException(409, "This upload was already processed")
    if body.entity not in ENTITIES:
        raise HTTPException(422, "Unknown entity")
    cols = set(up.detected_columns or [])
    bad = [c for c in body.mapping.values() if c not in cols]
    if bad:
        raise HTTPException(422, f"Mapped columns not in file: {bad}")
    missing = [f for f in ENTITIES[body.entity].required if f not in body.mapping]
    if missing:
        raise HTTPException(422, f"Required fields not mapped: {missing}")
    out = ingest_bytes(
        db,
        principal.tenant_id,
        up.content,
        up.filename,
        entity=body.entity,
        mapping=body.mapping,
        upload_id=up.id,
    )
    rep = out.result.report
    for r in out.result.rejected[:2000]:  # cap stored rejected rows
        db.add(
            RejectedRow(
                tenant_id=principal.tenant_id,
                upload_id=up.id,
                row_number=r["row_number"],
                reasons=r["reasons"],
                raw=r["raw"],
            )
        )
    up.entity, up.mapping, up.status = body.entity, body.mapping, "processed"
    up.rows_in, up.rows_accepted, up.rows_rejected = rep["rows_in"], out.rows_written, rep["rows_rejected"]
    up.dq_score, up.report = rep["dq_score"], rep
    audit(
        db,
        principal,
        "upload.confirm",
        entity_type="upload",
        entity_id=str(up.id),
        request=request,
        details={
            "entity": body.entity,
            "accepted": out.rows_written,
            "rejected": rep["rows_rejected"],
            "dq_score": rep["dq_score"],
        },
    )
    db.flush()
    return UploadOut.model_validate(up, from_attributes=True)


@router.get("", response_model=list[UploadOut], dependencies=[Depends(require(Perm.UPLOAD_DATA))])
def list_uploads(db: Session = Depends(tenant_db)) -> list[UploadOut]:
    return [
        UploadOut.model_validate(u, from_attributes=True)
        for u in db.execute(select(Upload).order_by(Upload.created_at.desc()).limit(50)).scalars()
    ]


@router.get("/{upload_id}/rejected", dependencies=[Depends(require(Perm.UPLOAD_DATA))])
def rejected(
    upload_id: uuid.UUID, limit: int = Query(100, le=1000), db: Session = Depends(tenant_db)
) -> list[dict]:
    rows = db.execute(
        select(RejectedRow)
        .where(RejectedRow.upload_id == upload_id)
        .order_by(RejectedRow.row_number)
        .limit(limit)
    ).scalars()
    return [{"row_number": r.row_number, "reasons": r.reasons, "raw": r.raw} for r in rows]
