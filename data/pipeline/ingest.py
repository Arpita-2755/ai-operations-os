"""One entry point for ingestion used by the upload API and by seeding: read -> map -> clean -> load."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from data.pipeline.cleaning import CleanResult, clean
from data.pipeline.loader import known_codes, load
from data.pipeline.mapping import MappingSuggestion, read_table, suggest_mapping

LOAD_ORDER = ["suppliers", "products", "customers", "inventory_snapshots", "purchase_orders", "sales"]


@dataclass
class IngestOutcome:
    suggestion: MappingSuggestion
    result: CleanResult
    rows_written: int


def ingest_frame(
    db: Session,
    tenant_id: uuid.UUID,
    df: pd.DataFrame,
    entity: str | None = None,
    mapping: dict[str, str] | None = None,
    upload_id: uuid.UUID | None = None,
    write: bool = True,
) -> IngestOutcome:
    suggestion = suggest_mapping(df, entity)
    final_mapping = mapping or suggestion.mapping
    refs = known_codes(db)
    result = clean(df, suggestion.entity if entity is None else entity, final_mapping, refs)
    written = load(db, tenant_id, result.entity, result.accepted, upload_id) if write else 0
    return IngestOutcome(suggestion, result, written)


def ingest_bytes(
    db: Session, tenant_id: uuid.UUID, content: bytes, filename: str, **kw: Any
) -> IngestOutcome:
    return ingest_frame(db, tenant_id, read_table(content, filename), **kw)
