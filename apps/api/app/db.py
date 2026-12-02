"""Database engine and tenant-scoped sessions.

Every request that touches business data runs inside `tenant_session(tenant_id)`, which executes, at the start of
the transaction:

    SET LOCAL ROLE aiops_app;                         -- NOBYPASSRLS, not table owner -> RLS applies
    SELECT set_config('app.tenant_id', :tid, true);   -- read by every RLS policy

Both settings are transaction-local, so a pooled connection can never leak one tenant's context into another
request. See ADR-005.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    # NullPool: serverless functions should not hold idle connections; Neon's pooled endpoint pools server-side.
    return create_engine(
        settings.sqlalchemy_url,
        poolclass=NullPool,
        connect_args={"connect_timeout": 15, "application_name": "aiops-api"},
    )


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False, autoflush=False)


def _apply_tenant_context(session: Session, tenant_id: uuid.UUID | str) -> None:
    role = get_settings().app_db_role
    if not role.replace("_", "").isalnum():  # role name is interpolated (cannot be a bind parameter)
        raise ValueError("invalid app_db_role")
    session.execute(text(f"SET LOCAL ROLE {role}"))
    session.execute(
        text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(uuid.UUID(str(tenant_id)))}
    )


@contextmanager
def tenant_session(tenant_id: uuid.UUID | str) -> Iterator[Session]:
    """Transaction with RLS enforced for one tenant. Commits on success, rolls back on error."""
    session = _session_factory()()
    try:
        _apply_tenant_context(session, tenant_id)
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def system_session() -> Iterator[Session]:
    """Owner-level session for migrations, seeding, auth lookups and batch jobs. Never used for user queries."""
    session = _session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
