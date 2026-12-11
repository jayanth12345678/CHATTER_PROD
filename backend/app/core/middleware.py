"""Cross-cutting HTTP guards: request ids, security headers, and CSRF origin checks."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.core.metrics import metrics
from app.settings import get_settings

logger = logging.getLogger("chatter.http")

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach a request id, measure duration, and never log sensitive payloads."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request",
            extra={
                "request_id": request_id,
                "event": f"{request.method} {request.url.path}",
                "duration_ms": duration_ms,
            },
        )
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Headers that cost nothing and close common browser-side holes."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        settings = get_settings()
        if settings.is_production and settings.session_cookie_secure:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )
        if not request.url.path.startswith(("/docs", "/redoc", "/openapi.json")):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; "
                "base-uri 'self'; "
                "frame-ancestors 'none'; "
                "form-action 'self'; "
                "img-src 'self' data:; "
                "font-src 'self'; "
                "style-src 'self' 'unsafe-inline'; "
                "script-src 'self' https://challenges.cloudflare.com; "
                "frame-src https://challenges.cloudflare.com; "
                "connect-src 'self' ws: wss: https://challenges.cloudflare.com",
            )
        return response


class RequestMetricsMiddleware(BaseHTTPMiddleware):
    """Low-cardinality request metrics, with the route template as the label."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path == "/metrics":
            return await call_next(request)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            metrics.inc(
                "chatter_http_errors_total",
                labels={"method": request.method, "path": _path_label(request)},
            )
            raise
        duration = time.perf_counter() - started
        labels = {
            "method": request.method,
            "path": _path_label(request),
            "status": str(response.status_code),
        }
        metrics.inc("chatter_http_requests_total", labels=labels)
        metrics.observe("chatter_http_request_seconds", duration, labels=labels)
        if response.status_code >= 500:
            metrics.inc(
                "chatter_http_errors_total",
                labels={"method": request.method, "path": _path_label(request)},
            )
        return response


def _path_label(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if isinstance(path, str) and path:
        return path
    raw = request.url.path
    if raw.startswith("/assets/"):
        return "/assets/*"
    return raw



class OriginGuardMiddleware(BaseHTTPMiddleware):
    """Reject cross-site unsafe requests. SameSite cookies are the second layer."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)
        self._allowed = set(get_settings().cors_origin_list)

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if (
            request.method in _UNSAFE_METHODS
            and request.url.path.startswith("/v1/")
            and (origin := request.headers.get("origin"))
            and origin not in self._allowed
        ):
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "ORIGIN_REJECTED",
                        "message": "This origin is not allowed.",
                        "retryable": False,
                    }
                },
                headers={"Cache-Control": "no-store"},
            )
        return await call_next(request)
