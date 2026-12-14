import asyncio
from typing import Literal

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.core.logging import get_logger
from app.db.redis import get_redis
from app.db.session import get_engine
from app.schemas.common import HealthStatus

router = APIRouter(tags=["system"])
log = get_logger(__name__)

_CHECK_TIMEOUT_S = 2.0


@router.get("/health/live")
async def live() -> HealthStatus:
    """Process is up. No dependency checks (used for restarts)."""
    return HealthStatus(status="ok")


@router.get("/health/ready", responses={503: {"model": HealthStatus}})
async def ready(response: Response) -> HealthStatus:
    """Dependencies reachable (used for routing traffic)."""

    async def check_db() -> None:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))

    async def check_redis() -> None:
        await get_redis().ping()

    checks: dict[str, Literal["ok", "fail"]] = {}
    for name, fn in (("database", check_db), ("redis", check_redis)):
        try:
            await asyncio.wait_for(fn(), _CHECK_TIMEOUT_S)
            checks[name] = "ok"
        except Exception as exc:
            log.warning("readiness_check_failed", check=name, error=type(exc).__name__)
            checks[name] = "fail"

    if all(v == "ok" for v in checks.values()):
        return HealthStatus(status="ok", checks=checks)
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthStatus(status="degraded", checks=checks)
