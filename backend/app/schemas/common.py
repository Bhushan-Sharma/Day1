from typing import Any, Literal

from pydantic import BaseModel


class Problem(BaseModel):
    """RFC 9457 problem details, as returned by every error response."""

    type: str
    title: str
    status: int
    detail: str
    code: str
    request_id: str | None = None
    errors: list[dict[str, Any]] | None = None


class HealthStatus(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, Literal["ok", "fail"]] = {}


PROBLEM_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": Problem},
    401: {"model": Problem},
    409: {"model": Problem},
    422: {"model": Problem},
}
