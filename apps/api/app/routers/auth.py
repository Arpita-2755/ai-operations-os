"""Authentication: login, refresh (rotating), logout, current user."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, text, update

from app.audit import audit
from app.config import get_settings
from app.db import system_session, tenant_session
from app.deps import current_principal
from app.limiter import limiter
from app.models import RefreshToken, Tenant, User
from app.rbac import PERMISSIONS, Role
from app.security import (
    Principal,
    create_access_token,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth2 token type, not a secret
    expires_in: int


class MeOut(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    tenant_id: uuid.UUID
    tenant_name: str
    is_demo: bool
    permissions: list[str]


def _issue(principal: Principal) -> TokenOut:
    s = get_settings()
    refresh, refresh_hash = new_refresh_token()
    with tenant_session(principal.tenant_id) as db:
        db.add(
            RefreshToken(
                tenant_id=principal.tenant_id,
                user_id=principal.user_id,
                token_hash=refresh_hash,
                expires_at=datetime.now(UTC) + timedelta(days=s.refresh_token_days),
            )
        )
    return TokenOut(
        access_token=create_access_token(principal),
        refresh_token=refresh,
        expires_in=s.access_token_minutes * 60,
    )


@router.post("/login", response_model=TokenOut)
@limiter.limit(lambda: get_settings().rate_limit_login)
def login(request: Request, body: LoginIn) -> TokenOut:
    with system_session() as db:
        row = db.execute(text("SELECT * FROM auth_lookup_user(:e)"), {"e": body.email}).mappings().first()
    ok = verify_password(body.password, row["password_hash"] if row else None)
    if not row or not ok or not row["is_active"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    principal = Principal(row["id"], row["tenant_id"], row["role"], body.email.lower())
    tokens = _issue(principal)
    with tenant_session(principal.tenant_id) as db:
        db.execute(update(User).where(User.id == principal.user_id).values(last_login_at=datetime.now(UTC)))
        audit(
            db, principal, "auth.login", entity_type="user", entity_id=str(principal.user_id), request=request
        )
    return tokens


@router.post("/refresh", response_model=TokenOut)
@limiter.limit("30/minute")
def refresh(request: Request, body: RefreshIn) -> TokenOut:
    h = hash_refresh_token(body.refresh_token)
    with system_session() as db:
        row = db.execute(text("SELECT * FROM auth_lookup_refresh(:h)"), {"h": h}).mappings().first()
    if not row or row["revoked_at"] is not None or row["expires_at"] < datetime.now(UTC):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    with tenant_session(row["tenant_id"]) as db:
        user = db.get(User, row["user_id"])
        if user is None or not user.is_active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User disabled")
        # rotation: atomically revoke the presented token; if a concurrent request already used it, refuse
        used = db.execute(
            update(RefreshToken)
            .where(RefreshToken.id == row["id"], RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
        if used.rowcount != 1:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
        principal = Principal(user.id, user.tenant_id, user.role, user.email)
    return _issue(principal)


@router.post("/logout", status_code=204)
def logout(request: Request, body: RefreshIn, principal: Principal = Depends(current_principal)) -> None:
    with tenant_session(principal.tenant_id) as db:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == hash_refresh_token(body.refresh_token))
            .values(revoked_at=datetime.now(UTC))
        )
        audit(
            db,
            principal,
            "auth.logout",
            entity_type="user",
            entity_id=str(principal.user_id),
            request=request,
        )


@router.get("/me", response_model=MeOut)
def me(principal: Principal = Depends(current_principal)) -> MeOut:
    with tenant_session(principal.tenant_id) as db:
        user = db.get(User, principal.user_id)
        tenant = db.execute(select(Tenant)).scalars().first()  # RLS: only the caller's tenant is visible
        if user is None or tenant is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown user")
        return MeOut(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            tenant_id=tenant.id,
            tenant_name=tenant.name,
            is_demo=tenant.is_demo,
            permissions=sorted(p.value for p in PERMISSIONS[Role(user.role)]),
        )
