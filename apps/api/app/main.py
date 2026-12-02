"""FastAPI application factory for AI Operations OS."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.config import get_settings
from app.limiter import limiter
from app.observability import RequestContextMiddleware, configure_logging, logger
from app.routers import actions, admin, analytics, auth, copilot, documents, health, intelligence, uploads


def create_app() -> FastAPI:
    configure_logging()
    s = get_settings()
    app = FastAPI(
        title=s.app_name,
        version="0.1.0",
        description=(
            "Multi-tenant operational intelligence API for SMEs. All business numbers are computed by SQL/ML; "
            "the copilot only orchestrates and explains. Demo data is SYNTHETIC."
        ),
    )
    app.state.limiter = limiter

    @app.middleware("http")
    async def _catch_all(request: Request, call_next):  # type: ignore[no-untyped-def]
        # innermost: unexpected errors become JSON 500s *inside* CORS, so browsers see the real status
        try:
            return await call_next(request)
        except Exception:  # noqa: BLE001 - last-resort handler, logged with request id
            rid = getattr(request.state, "request_id", None)
            logger.exception("unhandled error", extra={"request_id": rid, "path": request.url.path})
            return JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)

    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.origins,  # exact origins only, never "*"
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )
    app.add_middleware(RequestContextMiddleware)

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse({"detail": f"Rate limit exceeded: {exc.detail}"}, status_code=429)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        rid = getattr(request.state, "request_id", None)
        logger.exception("unhandled error", extra={"request_id": rid, "path": request.url.path})
        return JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)

    for r in (
        health.router,
        auth.router,
        analytics.router,
        intelligence.router,
        actions.router,
        admin.router,
        uploads.router,
        documents.router,
        copilot.router,
    ):
        app.include_router(r)
    return app


app = create_app()
