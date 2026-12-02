"""Tenant + user provisioning used by seeding scripts, tests and the admin API."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import system_session, tenant_session
from app.models import Tenant, User
from app.rbac import Role
from app.security import hash_password


@dataclass(frozen=True)
class UserSpec:
    email: str
    full_name: str
    role: Role
    password: str


def create_tenant(name: str, slug: str, *, industry: str | None = None, is_demo: bool = False) -> uuid.UUID:
    """Create (or return existing) tenant. Uses the system session because tenants are created before any tenant
    context exists."""
    with system_session() as db:
        existing = db.execute(select(Tenant.id).where(Tenant.slug == slug)).scalar()
        if existing:
            return existing
        t = Tenant(name=name, slug=slug, industry=industry, is_demo=is_demo)
        db.add(t)
        db.flush()
        return t.id


def create_users(tenant_id: uuid.UUID, users: list[UserSpec]) -> dict[str, uuid.UUID]:
    """Create users inside the tenant's RLS context (proves the write path respects tenant isolation)."""
    ids: dict[str, uuid.UUID] = {}
    with tenant_session(tenant_id) as db:
        for spec in users:
            ids[spec.email] = _upsert_user(db, tenant_id, spec)
    return ids


def _upsert_user(db: Session, tenant_id: uuid.UUID, spec: UserSpec) -> uuid.UUID:
    user = db.execute(select(User).where(User.email == spec.email.lower())).scalar()
    if user is None:
        user = User(
            tenant_id=tenant_id,
            email=spec.email.lower(),
            full_name=spec.full_name,
            role=spec.role.value,
            password_hash=hash_password(spec.password),
        )
        db.add(user)
        db.flush()
    else:
        user.full_name, user.role, user.password_hash = (
            spec.full_name,
            spec.role.value,
            hash_password(spec.password),
        )
    return user.id
