"""Turning an agent's side-effecting tool call into a stored proposal (never executing it).

The agent can only *propose*. The proposal freezes the validated arguments, a hash of
them, an expiry and a summary for the confirmation card. Execution happens only through
`app.services.action_service` after the user confirms over HTTP.
"""

import hashlib
import json
import uuid
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.core.logging import get_logger
from app.db.models import ActionProposal, Message
from app.llm.types import ToolCall
from app.tools.base import AnyTool, SideEffect, Tool, ToolContext
from app.tools.executor import ToolExecutor, ToolResult

log = get_logger(__name__)


def args_hash(tool: AnyTool, args: BaseModel) -> str:
    canonical = json.dumps(
        {"tool": tool.name, "version": tool.version, "args": args.model_dump(mode="json")},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def proposal_block(p: ActionProposal) -> dict[str, Any]:
    return {
        "type": "action_proposal",
        "proposal_id": str(p.id),
        "tool": p.tool_name,
        "side_effect": p.side_effect,
        "status": p.status,
        "summary": p.summary,
        "args_hash": p.args_hash,
        "expires_at": p.expires_at.isoformat(),
        "is_mock": p.is_mock,
        "outcome_message": p.outcome_message,
    }


async def sync_proposal_block(session: AsyncSession, p: ActionProposal) -> None:
    """Keep the stored confirmation card (in the assistant message) in step with the row."""
    if p.message_id is None:
        return
    message = await session.get(Message, p.message_id)
    if message is None or not message.blocks:
        return
    pid = str(p.id)
    blocks = [
        proposal_block(p)
        if b.get("type") == "action_proposal" and b.get("proposal_id") == pid
        else b
        for b in message.blocks
    ]
    message.blocks = blocks
    flag_modified(message, "blocks")


class ProposalStore:
    def __init__(self, executor: ToolExecutor):
        self.executor = executor

    async def propose(
        self, call: ToolCall, ctx: ToolContext, *, allowed: set[str]
    ) -> tuple[ToolResult, dict[str, Any] | None]:
        """Validate and store a proposal. Returns the result the model sees and the card."""
        tool = self.executor.registry.get(call.name)
        if tool is None or call.name not in allowed or tool.side_effect is SideEffect.READ:
            return await self.executor.execute(call, ctx, allowed=set()), None  # audited reject
        base: dict[str, Any] = {
            "source": "Awaiting your confirmation",
            "is_mock": tool.is_mock,
            "activity_label": tool.activity_label,
        }
        if ctx.user_id is None or ctx.conversation_id is None:
            raise RuntimeError("proposals need a user and a conversation")
        try:
            args = tool.input_model.model_validate(call.args)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'input'}: {e['msg']}" for e in exc.errors()
            )
            return (
                ToolResult(
                    call.id,
                    tool.name,
                    ok=False,
                    error_code="invalid_arguments",
                    error=f"Invalid arguments: {problems}. Ask the user for the missing details.",
                    **base,
                ),
                None,
            )
        try:
            summary = tool.describe(args)
        except Exception:
            log.exception("describe_failed", tool=tool.name)
            summary = Tool.describe(tool, args)
        if tool.side_effect is SideEffect.FINANCIAL and not summary.total:
            raise RuntimeError(f"{tool.name} must report a total for its confirmation card")

        async with self.executor.sessionmaker() as session:
            # A newer proposal for the same tool replaces older pending ones, so two cards
            # can never book the same thing twice.
            older = list(
                (
                    await session.execute(
                        select(ActionProposal).where(
                            ActionProposal.conversation_id == ctx.conversation_id,
                            ActionProposal.tool_name == tool.name,
                            ActionProposal.status == "pending",
                        )
                    )
                ).scalars()
            )
            for old in older:
                old.status = "cancelled"
                old.decided_at = ctx.now
                old.outcome_message = "Replaced by a newer proposal."
                await sync_proposal_block(session, old)
            proposal = ActionProposal(
                id=uuid.uuid4(),
                user_id=ctx.user_id,
                conversation_id=ctx.conversation_id,
                tool_name=tool.name,
                tool_version=tool.version,
                side_effect=tool.side_effect.value,
                is_mock=tool.is_mock,
                args=args.model_dump(mode="json"),
                args_hash=args_hash(tool, args),
                summary=summary.model_dump(mode="json"),
                status="pending",
                expires_at=ctx.now + timedelta(seconds=tool.confirmation_ttl_seconds),
            )
            session.add(proposal)
            await session.commit()
            await session.refresh(proposal)

        log.info("action_proposed", tool=tool.name, proposal_id=str(proposal.id))
        data = {
            "status": "awaiting_user_confirmation",
            "proposal_id": str(proposal.id),
            "action": summary.title,
            "expires_at": proposal.expires_at.isoformat(),
            "instructions": (
                "Nothing has happened yet. The user now sees a confirmation card with these "
                "details and Confirm / Cancel buttons. Briefly ask them to review and confirm. "
                "Do not say or imply that the action is done."
            ),
        }
        if tool.is_mock:
            data["warning"] = "MOCK integration: confirming will not do anything real."
        result = ToolResult(call.id, tool.name, ok=True, data=data, fetched_at=ctx.now, **base)
        return result, proposal_block(proposal)


async def link_proposals_to_message(
    session: AsyncSession, proposal_ids: list[str], message_id: uuid.UUID
) -> None:
    if not proposal_ids:
        return
    await session.execute(
        update(ActionProposal)
        .where(ActionProposal.id.in_([uuid.UUID(p) for p in proposal_ids]))
        .values(message_id=message_id)
    )
