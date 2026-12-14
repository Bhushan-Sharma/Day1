import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from opentelemetry import trace

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.tracing import setup_tracing, shutdown_tracing, trace_id_of
from app.db.redis import get_redis
from app.db.session import get_engine, get_sessionmaker
from app.llm.gateway import get_llm_gateway
from app.orchestrator.checkpointer import open_checkpointer
from app.orchestrator.graph import Orchestrator
from app.tools.catalog import get_tool_registry
from app.tools.executor import ToolExecutor
from app.tools.http import get_http_client

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    log.info("startup", environment=settings.environment)
    pool = None
    checkpointer: BaseCheckpointSaver[Any]
    try:
        checkpointer, pool = await open_checkpointer(settings.database_url)
    except Exception as exc:
        # The chat is open to anyone: keep serving it without PostgreSQL. DB-backed
        # endpoints answer 503 and the frontend uses the stateless chat instead.
        log.warning("database_unavailable_at_startup", error=type(exc).__name__)
        checkpointer = InMemorySaver()
    registry = get_tool_registry()
    executor = ToolExecutor(registry, get_sessionmaker(), get_redis())
    gateway = get_llm_gateway()
    app.state.orchestrator = Orchestrator(gateway, checkpointer, registry, executor)
    # No checkpointer, no actions: works with neither PostgreSQL nor a session.
    app.state.stateless_orchestrator = Orchestrator(
        gateway, None, registry, executor, allow_actions=False
    )
    log.info("tools_registered", tools=[t.name for t in registry.all()])
    yield
    await get_http_client().aclose()
    if pool is not None:
        await pool.close()
    await get_redis().aclose()
    await get_engine().dispose()
    shutdown_tracing()  # flush pending spans
    log.info("shutdown")


def _operation_id(route: APIRoute) -> str:
    # Stable, readable operationIds -> nicer generated TypeScript client.
    return route.name


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json, secrets=settings.secret_values())
    setup_tracing(settings)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        generate_unique_id_function=_operation_id,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Trace-ID"],
    )

    allowed_origins = set(settings.cors_origins)

    @app.middleware("http")
    async def reject_cross_site_writes(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # The session is a cookie, so block state-changing requests from other sites (CSRF).
        # SameSite=Lax already does this in browsers; this is defence in depth.
        origin = request.headers.get("origin")
        if (
            request.method not in {"GET", "HEAD", "OPTIONS"}
            and origin
            and origin not in allowed_origins
            and origin != f"{request.url.scheme}://{request.url.netloc}"
        ):
            return JSONResponse(
                {
                    "type": "about:blank#forbidden",
                    "title": "Forbidden",
                    "status": 403,
                    "detail": "Cross-site request blocked.",
                    "code": "forbidden",
                },
                status_code=403,
                media_type="application/problem+json",
            )
        return await call_next(request)

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming = request.headers.get("x-request-id", "")
        request_id = incoming if 0 < len(incoming) <= 64 else uuid.uuid4().hex
        request.state.request_id = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        start = time.perf_counter()
        # FastAPI's native telemetry opens the server span (it honours an incoming W3C
        # traceparent and stays open until a streamed reply ends). Tag it and correlate logs.
        current = trace.get_current_span()
        trace_id = trace_id_of(current)
        if trace_id:
            current.set_attribute("request.id", request_id)
            structlog.contextvars.bind_contextvars(trace_id=trace_id)
        response = await call_next(request)
        if trace_id:
            response.headers["X-Trace-ID"] = trace_id
        response.headers["X-Request-ID"] = request_id
        if request.url.path == "/api/v1/health/live":
            return response  # polled every few seconds by container health checks
        log.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=round((time.perf_counter() - start) * 1000, 1),
        )
        return response

    register_exception_handlers(app)
    app.include_router(api_router)

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, Any]:
        # People open the API address in a browser: point them to the app instead of a 404.
        return {
            "name": settings.app_name,
            "message": "This is the API server. The chat app runs separately.",
            "app": settings.cors_origins[0] if settings.cors_origins else None,
            "docs": None if settings.is_production else "/docs",
            "health": "/api/v1/health/ready",
        }

    return app


app = create_app()
