"""Shared tool plumbing: result envelope, error taxonomy, guard decorator and a
fault injector used to demonstrate/test retry behaviour.

Every tool returns the same JSON-able envelope::

    {"ok": True,  "data": {...}, "error": None}
    {"ok": False, "data": {},    "error": {"type": ..., "message": ..., "details": {...}}}

Error types decide what the agent does next:

    transient          -> retry (max 2) with the SAME idempotency key
    invalid_input      -> never retried; ask the user to correct the input
    conflict           -> state changed under us (e.g. slot taken); re-plan
    unavailable        -> resource exhausted (e.g. out of stock); re-plan
    not_found          -> unknown entity
    validation_failed  -> a write happened but verification did not match
    internal           -> unexpected bug; apologise, never claim success
"""
from __future__ import annotations

import functools
import logging
import sqlite3
from collections import Counter
from typing import Any, Callable

from pydantic import BaseModel

log = logging.getLogger("tools")

TRANSIENT = "transient"
INVALID_INPUT = "invalid_input"
CONFLICT = "conflict"
UNAVAILABLE = "unavailable"
NOT_FOUND = "not_found"
VALIDATION_FAILED = "validation_failed"
INTERNAL = "internal"


class TransientToolError(Exception):
    """Temporary failure (timeout, locked DB, upstream 5xx). Safe to retry."""


class ToolError(BaseModel):
    type: str
    message: str
    details: dict[str, Any] = {}


class ToolResult(BaseModel):
    ok: bool
    data: dict[str, Any] = {}
    error: ToolError | None = None


def ok(**data: Any) -> dict:
    return ToolResult(ok=True, data=data).model_dump()


def fail(error_type: str, message: str, **details: Any) -> dict:
    return ToolResult(ok=False, error=ToolError(type=error_type, message=message, details=details)).model_dump()


# ------------------------------------------------------------ fault injection
class FaultInjector:
    """Programmable failures for demos and tests (no effect unless armed).

    ``phase="before"``       fails before any DB change.
    ``phase="after_commit"`` fails AFTER the write committed -- the nasty case
                             where a naive retry would create a duplicate.
    """

    def __init__(self) -> None:
        self._rules: dict[str, list[dict]] = {}
        self.calls: Counter[str] = Counter()

    def fail_next(self, tool: str, times: int = 1, phase: str = "before") -> None:
        self._rules.setdefault(tool, []).append({"times": times, "phase": phase})

    def reset(self) -> None:
        self._rules.clear()
        self.calls.clear()

    def check(self, tool: str, phase: str) -> None:
        for rule in self._rules.get(tool, []):
            if rule["phase"] == phase and rule["times"] > 0:
                rule["times"] -= 1
                raise TransientToolError(f"injected {phase} failure in {tool}")


faults = FaultInjector()


def guarded(tool_name: str) -> Callable:
    """Wrap a tool body: count calls, honour fault injection, never raise."""

    def deco(fn: Callable[..., dict]) -> Callable[..., dict]:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> dict:
            faults.calls[tool_name] += 1
            try:
                faults.check(tool_name, "before")
                return fn(*args, **kwargs)
            except TransientToolError as exc:
                log.warning("%s transient failure: %s", tool_name, exc)
                return fail(TRANSIENT, "The service is temporarily unavailable.", reason=str(exc))
            except sqlite3.OperationalError as exc:  # locked DB, disk I/O...
                log.warning("%s database error: %s", tool_name, exc)
                return fail(TRANSIENT, "The database is temporarily unavailable.", reason=str(exc))
            except Exception as exc:  # noqa: BLE001 - last line of defence
                log.exception("%s crashed", tool_name)
                return fail(INTERNAL, "Unexpected error while running the operation.", reason=str(exc))

        return wrapper

    return deco
