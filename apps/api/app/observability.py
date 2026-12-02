"""Structured JSON logging with request IDs, security headers and Prometheus-format metrics (no extra deps)."""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from collections import defaultdict
from threading import Lock

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("aiops")
_LOG_KEYS = ("request_id", "path", "method", "status", "duration_ms", "tenant", "user")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key in _LOG_KEYS:
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging() -> None:
    root = logging.getLogger("aiops")
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    root.setLevel(logging.INFO)
    root.propagate = False


class Metrics:
    """Tiny in-process counter/histogram store rendered in Prometheus text format at /metrics."""

    BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)

    def __init__(self) -> None:
        self._lock = Lock()
        self.requests: dict[tuple[str, str, int], int] = defaultdict(int)
        self.latency_buckets: dict[str, list[int]] = defaultdict(lambda: [0] * (len(self.BUCKETS) + 1))
        self.latency_sum: dict[str, float] = defaultdict(float)

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        with self._lock:
            self.requests[(method, route, status)] += 1
            idx = next((i for i, b in enumerate(self.BUCKETS) if seconds <= b), len(self.BUCKETS))
            self.latency_buckets[route][idx] += 1
            self.latency_sum[route] += seconds

    def render(self) -> str:
        lines = ["# HELP aiops_http_requests_total HTTP requests", "# TYPE aiops_http_requests_total counter"]
        with self._lock:
            for (m, r, s), n in sorted(self.requests.items()):
                lines.append(f'aiops_http_requests_total{{method="{m}",route="{r}",status="{s}"}} {n}')
            lines += [
                "# HELP aiops_http_request_seconds request latency",
                "# TYPE aiops_http_request_seconds histogram",
            ]
            for r, counts in sorted(self.latency_buckets.items()):
                cum = 0
                for b, c in zip((*self.BUCKETS, "+Inf"), counts, strict=True):
                    cum += c
                    lines.append(f'aiops_http_request_seconds_bucket{{route="{r}",le="{b}"}} {cum}')
                lines.append(f'aiops_http_request_seconds_sum{{route="{r}"}} {self.latency_sum[r]:.6f}')
                lines.append(f'aiops_http_request_seconds_count{{route="{r}"}} {cum}')
        return "\n".join(lines) + "\n"


METRICS = Metrics()

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}
_DOC_PATHS = ("/docs", "/redoc", "/openapi.json")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        rid = (request.headers.get("x-request-id") or uuid.uuid4().hex)[:64]
        request.state.request_id = rid
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            elapsed = time.perf_counter() - start
            route = getattr(request.scope.get("route"), "path", "unmatched")
            METRICS.observe(request.method, route, status, elapsed)
            p = getattr(request.state, "principal", None)
            logger.info(
                "request",
                extra={
                    "request_id": rid,
                    "path": request.url.path,
                    "method": request.method,
                    "status": status,
                    "duration_ms": round(elapsed * 1000, 1),
                    "tenant": str(p.tenant_id) if p else None,
                    "user": str(p.user_id) if p else None,
                },
            )
        response.headers["X-Request-ID"] = rid
        for k, v in SECURITY_HEADERS.items():
            if k == "Content-Security-Policy" and request.url.path in _DOC_PATHS:
                continue  # Swagger UI needs scripts
            response.headers.setdefault(k, v)
        return response
