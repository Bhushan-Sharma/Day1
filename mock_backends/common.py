"""Shared helpers for the MOCK backend services.

These mock services stand in for the real Clinic Management and Flourish
backends. They are deliberately realistic (computed availability, capacity,
conflicts, idempotency, validation errors, injectable faults) so the agent can
be exercised end-to-end, but they keep data in memory only.
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Callable, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

Clock = Callable[[], datetime]


def system_clock() -> datetime:
    return datetime.now().replace(second=0, microsecond=0)


def api_error(status: int, code: str, message: str, **details) -> JSONResponse:
    """Uniform error envelope used by both mock services."""
    body = {"error": {"code": code, "message": message}}
    if details:
        body["error"]["details"] = details
    return JSONResponse(status_code=status, content=body)


def stable_fraction(*parts: str) -> float:
    """Deterministic pseudo-random number in [0, 1) used to seed existing bookings."""
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()
    return int(digest[:8], 16) / 0xFFFFFFFF


class FaultConfig(BaseModel):
    fail_next: int = 0
    status: int = 503


def install_fault_injection(app: FastAPI) -> None:
    """Adds POST /_admin/faults so tests and demos can simulate backend outages."""
    app.state.faults = FaultConfig()

    @app.post("/_admin/faults")
    async def set_faults(config: FaultConfig):
        app.state.faults = config
        return {"ok": True, "faults": config.model_dump()}

    @app.middleware("http")
    async def inject_faults(request: Request, call_next):
        faults: FaultConfig = app.state.faults
        if faults.fail_next > 0 and not request.url.path.startswith("/_admin"):
            faults.fail_next -= 1
            return api_error(faults.status, "backend_unavailable", "Simulated backend outage.")
        return await call_next(request)


def parse_iso_datetime(value: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
