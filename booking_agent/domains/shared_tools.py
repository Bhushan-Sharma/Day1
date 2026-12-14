"""Environment-neutral tools (conversation control, not business logic)."""
from __future__ import annotations

from typing import Any, Dict, List

from ..core.conversation import Session
from ..core.runtime import BUSINESS_ENVIRONMENTS
from ..core.tools import Tool, ToolContext, fail, ok


async def select_business_context(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    env = args.get("business")
    if env not in BUSINESS_ENVIRONMENTS:
        return fail("invalid_arguments", f"business must be one of {list(BUSINESS_ENVIRONMENTS)}.")
    runtime = ctx.session.runtime
    previous = runtime.active_environment
    try:
        runtime.switch_to(env)
    except PermissionError as exc:
        return fail("environment_locked", str(exc))
    discarded = None
    if ctx.session.pending and ctx.session.pending.environment != env:
        discarded = ctx.session.pending.summary
        ctx.session.pending = None
    return ok(
        {"active_environment": env, "previous_environment": previous, "discarded_unconfirmed_booking": discarded},
        note=f"The {env} playbook and tools are now active.",
    )


async def discard_pending_booking(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    pending = ctx.session.pending
    ctx.session.pending = None
    if not pending:
        return ok({"discarded": None}, note="There was no unconfirmed booking.")
    return ok({"discarded": pending.summary}, note="Nothing was booked.")


def _auto_mode(session: Session) -> bool:
    return not session.runtime.locked


def _has_pending(session: Session) -> bool:
    return session.pending is not None


def shared_tools() -> List[Tool]:
    return [
        Tool(
            "select_business_context",
            "Set which business this conversation is about: 'clinic' (medical appointments) or 'flourish' "
            "(classes/workshops). Only call when the user's intent clearly indicates the business or they "
            "told you. Switching business discards any unconfirmed booking.",
            {
                "type": "object",
                "properties": {"business": {"type": "string", "enum": list(BUSINESS_ENVIRONMENTS)}},
                "required": ["business"],
            },
            select_business_context,
            "shared",
            available=_auto_mode,
        ),
        Tool(
            "discard_pending_booking",
            "Discard the prepared-but-unconfirmed booking when the user cancels or no longer wants it.",
            {"type": "object", "properties": {}},
            discard_pending_booking,
            "shared",
            available=_has_pending,
        ),
    ]
