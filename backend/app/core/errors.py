"""RFC 9457 problem+json errors and exception handlers.

Every error response has the shape:
    {"type": ..., "title": ..., "status": ..., "detail": ..., "code": ..., "request_id": ...}
Internal details (stack traces, SQL, provider responses) are never returned to clients.
"""

from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_MEDIA_TYPE = "application/problem+json"
log = structlog.get_logger(__name__)


class AppError(Exception):
    """Base class for expected, client-facing errors."""

    status_code: int = 400
    code: str = "bad_request"
    title: str = "Bad request"

    def __init__(
        self,
        detail: str | None = None,
        *,
        extra: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(detail or self.title)
        self.detail = detail or self.title
        self.extra = extra or {}
        self.headers = headers


class NotFoundError(AppError):
    status_code, code, title = 404, "not_found", "Not found"


class ConflictError(AppError):
    status_code, code, title = 409, "conflict", "Conflict"


class SessionRequiredError(AppError):
    """No valid guest session cookie. The client should call POST /session first."""

    status_code, code, title = 401, "session_required", "Session required"


class PermissionDeniedError(AppError):
    status_code, code, title = 403, "forbidden", "Forbidden"


class RateLimitedError(AppError):
    status_code, code, title = 429, "rate_limited", "Too many requests"

    def __init__(self, detail: str, retry_after: int):
        super().__init__(
            detail, extra={"retry_after": retry_after}, headers={"Retry-After": str(retry_after)}
        )


class ServiceUnavailableError(AppError):
    status_code, code, title = 503, "service_unavailable", "Service unavailable"


class DatabaseUnavailableError(ServiceUnavailableError):
    code, title = "database_unavailable", "Database unavailable"


def _problem(
    request: Request,
    status: int,
    code: str,
    title: str,
    detail: str,
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"about:blank#{code}",
        "title": title,
        "status": status,
        "detail": detail,
        "code": code,
        "request_id": getattr(request.state, "request_id", None),
        **extra,
    }
    return JSONResponse(body, status_code=status, media_type=PROBLEM_MEDIA_TYPE, headers=headers)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return _problem(
            request, exc.status_code, exc.code, exc.title, exc.detail, exc.headers, **exc.extra
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": list(e.get("loc", [])), "msg": e.get("msg"), "type": e.get("type")}
            for e in exc.errors()
        ]
        return _problem(
            request,
            422,
            "validation_error",
            "Validation failed",
            "The request is invalid.",
            errors=errors,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _problem(
            request, exc.status_code, f"http_{exc.status_code}", str(exc.detail), str(exc.detail)
        )

    async def _maybe_database_down(request: Request, exc: Exception) -> JSONResponse:
        # Registered per exception type (not via the catch-all), so Starlette treats the
        # error as handled instead of re-raising it after the response.
        from app.db import availability

        if availability.is_unavailable_error(exc):
            availability.mark_down()
            log.warning("database_unavailable", path=request.url.path, error=type(exc).__name__)
            return _problem(
                request,
                503,
                DatabaseUnavailableError.code,
                DatabaseUnavailableError.title,
                "Saved chats are temporarily unavailable. You can keep chatting without history.",
                {"Retry-After": "10"},
            )
        return await _unhandled(request, exc)

    from redis import exceptions as redis_exc
    from sqlalchemy import exc as sa_exc

    for exc_type in (
        OSError,
        TimeoutError,
        sa_exc.DBAPIError,
        sa_exc.TimeoutError,
        redis_exc.ConnectionError,
        redis_exc.TimeoutError,
    ):
        app.add_exception_handler(exc_type, _maybe_database_down)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", path=request.url.path)
        return _problem(
            request,
            500,
            "internal_error",
            "Internal server error",
            "An unexpected error occurred.",
        )
