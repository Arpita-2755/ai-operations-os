"""Liveness, readiness and metrics endpoints (unauthenticated, no tenant data)."""

from __future__ import annotations

import time

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.config import get_settings
from app.db import system_session
from app.observability import METRICS

router = APIRouter(tags=["health"])
_START = time.time()


@router.get("/health")
def health() -> dict[str, object]:
    s = get_settings()
    return {
        "status": "ok",
        "service": s.app_name,
        "version": s.git_sha,
        "uptime_s": round(time.time() - _START, 1),
    }


@router.get("/ready")
def ready(response: Response) -> dict[str, object]:
    checks: dict[str, object] = {}
    try:
        t0 = time.perf_counter()
        with system_session() as db:
            rev = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
            vec = db.execute(text("SELECT extversion FROM pg_extension WHERE extname='vector'")).scalar()
        checks.update(
            database="ok", migration=rev, pgvector=vec, db_ms=round((time.perf_counter() - t0) * 1000)
        )
    except Exception as exc:  # noqa: BLE001 - readiness reports, never raises
        checks["database"] = f"error: {type(exc).__name__}"
        response.status_code = 503
    s = get_settings()
    checks["llm"] = "configured" if s.llm_api_key else "fallback-only"
    return {"status": "ready" if response.status_code != 503 else "not-ready", "checks": checks}


@router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(METRICS.render(), media_type="text/plain; version=0.0.4")
