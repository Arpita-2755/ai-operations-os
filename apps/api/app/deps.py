"""FastAPI dependencies: authentication, permission checks, tenant-scoped DB session."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import tenant_session
from app.rbac import Perm, has_perm
from app.security import Principal, decode_access_token

_bearer = HTTPBearer(auto_error=False)


def current_principal(
    request: Request, creds: HTTPAuthorizationCredentials | None = Depends(_bearer)
) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"}
        )
    try:
        principal = decode_access_token(creds.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token expired") from exc
    except (jwt.InvalidTokenError, ValueError, KeyError) as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from exc
    request.state.principal = principal
    return principal


def require(perm: Perm) -> Callable[..., Principal]:
    def checker(principal: Principal = Depends(current_principal)) -> Principal:
        if not has_perm(principal.role, perm):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"Role '{principal.role}' lacks permission '{perm.value}'"
            )
        return principal

    return checker


def tenant_db(principal: Principal = Depends(current_principal)) -> Iterator[Session]:
    """DB session bound to the caller's tenant with RLS enforced (tenant comes from the signed token only)."""
    with tenant_session(principal.tenant_id) as session:
        yield session
