"""Organisation administration: users (Analyst/Admin + Owner) and the audit-log viewer."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import audit
from app.deps import require, tenant_db
from app.models import AuditLog, User
from app.rbac import Perm, Role
from app.security import Principal, hash_password

router = APIRouter(tags=["admin"])


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class UserIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    role: Role
    password: str = Field(min_length=15, max_length=128)  # NIST SP 800-63B-4: >= 15 for single-factor


class UserPatch(BaseModel):
    role: Role | None = None
    is_active: bool | None = None


def _guard_role_change(principal: Principal, current: str | None, new: str | None) -> None:
    """Separation of duties: only an owner may grant the owner role or modify an owner account."""
    if principal.role != Role.OWNER.value and (new == Role.OWNER.value or current == Role.OWNER.value):
        raise HTTPException(403, "Only an owner can grant or modify the owner role")


@router.get("/users", response_model=list[UserOut])
def list_users(
    _: Principal = Depends(require(Perm.MANAGE_USERS)), db: Session = Depends(tenant_db)
) -> list[UserOut]:
    return [
        UserOut.model_validate(u, from_attributes=True)
        for u in db.execute(select(User).order_by(User.created_at)).scalars()
    ]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(
    body: UserIn,
    request: Request,
    principal: Principal = Depends(require(Perm.MANAGE_USERS)),
    db: Session = Depends(tenant_db),
) -> UserOut:
    u = User(
        tenant_id=principal.tenant_id,
        email=body.email.lower(),
        full_name=body.full_name,
        role=body.role.value,
        password_hash=hash_password(body.password),
    )
    _guard_role_change(principal, None, body.role.value)
    db.add(u)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "A user with this email already exists") from exc
    audit(
        db,
        principal,
        "user.create",
        entity_type="user",
        entity_id=str(u.id),
        request=request,
        details={"email": u.email, "role": u.role},
    )
    return UserOut.model_validate(u, from_attributes=True)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    body: UserPatch,
    request: Request,
    principal: Principal = Depends(require(Perm.MANAGE_USERS)),
    db: Session = Depends(tenant_db),
) -> UserOut:
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    if u.id == principal.user_id and (body.is_active is False or body.role is not None):
        raise HTTPException(400, "You cannot change your own role or deactivate yourself")
    _guard_role_change(principal, u.role, body.role.value if body.role else None)
    if u.id == principal.user_id and body.is_active is False:
        raise HTTPException(400, "You cannot deactivate yourself")
    changes: dict[str, Any] = {}
    if body.role is not None:
        changes["role"] = [u.role, body.role.value]
        u.role = body.role.value
    if body.is_active is not None:
        changes["is_active"] = [u.is_active, body.is_active]
        u.is_active = body.is_active
    audit(
        db,
        principal,
        "user.update",
        entity_type="user",
        entity_id=str(u.id),
        request=request,
        details=changes,
    )
    return UserOut.model_validate(u, from_attributes=True)


class AuditOut(BaseModel):
    id: int
    created_at: datetime
    user_email: str | None
    action: str
    entity_type: str | None
    entity_id: str | None
    details: dict[str, Any] | None
    request_id: str | None


@router.get("/audit", response_model=list[AuditOut])
def audit_log(
    action: str | None = None,
    limit: int = Query(100, le=500),
    before_id: int | None = None,
    _: Principal = Depends(require(Perm.VIEW_AUDIT)),
    db: Session = Depends(tenant_db),
) -> list[AuditOut]:
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if action:
        q = q.where(AuditLog.action.like(f"{action}%"))
    if before_id:
        q = q.where(AuditLog.id < before_id)
    return [AuditOut.model_validate(a, from_attributes=True) for a in db.execute(q).scalars()]
