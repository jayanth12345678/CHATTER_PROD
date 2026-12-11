"""Application assembly: middleware, routes, lifecycle, and the built SPA."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import (
    connections,
    health,
    icebreakers,
    legal,
    moderation_dashboard,
    observability,
    presence,
    sessions,
    vibes,
    ws,
)
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.core.middleware import (
    OriginGuardMiddleware,
    RequestContextMiddleware,
    RequestMetricsMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.observability import init_error_reporting
from app.core.security import now_utc
from app.core.static import SPAStaticFiles
from app.db.redis import close_redis, get_pubsub_redis
from app.db.session import dispose_engine
from app.realtime.hub import PubSubHub
from app.services.maintenance import maintenance_loop
from app.settings import get_settings

configure_logging()
logger = logging.getLogger("chatter.app")

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    init_error_reporting()
    app.state.started_at = now_utc()
    hub = PubSubHub(get_pubsub_redis())
    app.state.hub = hub
    await hub.start()
    stop = asyncio.Event()
    maintenance = asyncio.create_task(maintenance_loop(stop), name="maintenance")
    logger.info(
        "chatter api started",
        extra={"event": f"env={settings.app_env}"},
    )
    try:
        yield
    finally:
        stop.set()
        maintenance.cancel()
        with suppress(asyncio.CancelledError):
            await maintenance
        await hub.stop()
        await close_redis()
        await dispose_engine()
        logger.info("chatter api stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    settings.validate_production()
    docs_enabled = not settings.is_production

    app = FastAPI(
        title="Chatter API",
        description=(
            "Anonymous 1:1 chat. HTTP for identity, consent and legal content; "
            "one WebSocket at /ws for everything realtime."
        ),
        version="1.0.0",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.as_payload()},
            headers={"Cache-Control": "no-store"},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = []
        for error in exc.errors():
            location = ".".join(
                str(part) for part in error.get("loc", ()) if part != "body"
            )
            details.append(
                {
                    "field": location or "body",
                    "message": str(error.get("msg", "Invalid value.")),
                }
            )
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Please check the highlighted fields.",
                    "retryable": False,
                    "details": {"fields": details},
                }
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = {
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            429: "RATE_LIMITED",
        }.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": code,
                    "message": str(exc.detail) if exc.detail else "Request failed.",
                    "retryable": exc.status_code >= 500,
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled http error",
            extra={
                "request_id": getattr(request.state, "request_id", None),
                "event": f"{request.method} {request.url.path}",
            },
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL",
                    "message": "Something went wrong. Try again.",
                    "retryable": True,
                }
            },
        )

    # Outer to inner: CORS -> origin guard -> request context -> metrics -> security headers.
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestMetricsMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(OriginGuardMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["content-type", "x-request-id"],
        expose_headers=["x-request-id"],
        max_age=600,
    )
    if settings.trust_proxy_headers:
        # TLS usually terminates at nginx/Caddy/Cloudflare. Trusting forwarded
        # headers is opt-in because it is spoofable when the app is exposed
        # directly; the compose template binds the API to loopback.
        from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")

    app.include_router(health.router)
    app.include_router(observability.router)
    app.include_router(moderation_dashboard.router)
    app.include_router(icebreakers.router)
    app.include_router(legal.router)
    app.include_router(presence.router)
    app.include_router(connections.router)
    app.include_router(sessions.router)
    app.include_router(vibes.router)
    app.include_router(ws.router)

    dist = settings.frontend_dist_path
    if dist.is_dir():
        app.mount("/", SPAStaticFiles(dist), name="spa")
    else:

        @app.get("/", include_in_schema=False)
        async def dev_root() -> dict[str, str]:
            return {
                "service": "chatter-api",
                "message": "Frontend is not built. Run the Vite dev server on :5173.",
                "docs": "/docs",
            }

    return app


app = create_app()
