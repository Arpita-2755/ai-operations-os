"""Append-only audit trail helper (rows are immutable in the DB: trigger + revoked privileges)."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog
from app.security import Principal


def audit(
    session: Session,
    principal: Principal,
    action: str,
    *,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict[str, Any] | None = None,
    request: Request | None = None,
) -> None:
    session.add(
        AuditLog(
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            user_email=principal.email,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
            request_id=getattr(request.state, "request_id", None) if request else None,
            ip=request.client.host if request and request.client else None,
        )
    )
