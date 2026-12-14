"""Confirming or cancelling a proposed action. The only path to a side effect.

confirm():
  1. owner check (404 for others), rate limit, expiry, `args_hash` must match the card
     the user saw, FINANCIAL actions must echo the exact total
  2. conversation lock (never interleave with a streaming reply)
  3. atomic compare-and-set pending -> executing (a double click or two tabs can only
     win once)
  4. run the tool once with the *stored* arguments and the proposal id as idempotency key
  5. record succeeded / failed / pending_verification, add an outcome message to the
     conversation (so the agent knows what happened) and update the card
"""

import uuid
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.actions.proposals import args_hash, sync_proposal_block
from app.core import locks, rate_limit
from app.core.clock import utcnow
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.logging import get_logger
from app.db.models import ActionProposal, Conversation, Message, User
from app.tools.base import ToolContext
from app.tools.executor import ToolExecutor

log = get_logger(__name__)

_STATUS_FOR_OUTCOME = {
    "succeeded": "succeeded",
    "failed": "failed",
    "unknown": "pending_verification",
}


class ActionExpiredError(ConflictError):
    code, title = "action_expired", "Action expired"


class ActionNotPendingError(ConflictError):
    code, title = "action_not_pending", "Action already decided"


class ActionChangedError(ConflictError):
    code, title = "action_changed", "Action changed"


class AmountMismatchError(AppError):
    status_code, code, title = 422, "amount_mismatch", "Amount not confirmed"


class ActionService:
    def __init__(self, session: AsyncSession, redis: Redis, executor: ToolExecutor):
        self.session = session
        self.redis = redis
        self.executor = executor

    async def get(self, user: User, proposal_id: uuid.UUID) -> ActionProposal:
        p = await self.session.get(ActionProposal, proposal_id)
        if p is None or p.user_id != user.id:
            raise NotFoundError("Action not found.")
        if p.status == "pending" and p.expires_at <= utcnow():
            await self._finish(p, "expired", "This request expired before it was confirmed.")
            await self.session.commit()
        return p

    async def cancel(self, user: User, proposal_id: uuid.UUID) -> ActionProposal:
        p = await self.get(user, proposal_id)
        won = await self._transition(p, "cancelled")
        if not won:
            await self.session.refresh(p)
            raise ActionNotPendingError(f"This action is already {p.status.replace('_', ' ')}.")
        await self.session.refresh(p)
        await self._finish(p, "cancelled", "Cancelled. Nothing was done.", add_message=True)
        await self.session.commit()
        return p

    async def confirm(
        self,
        user: User,
        proposal_id: uuid.UUID,
        *,
        confirmed_hash: str,
        confirm_total: str | None = None,
    ) -> ActionProposal:
        await rate_limit.hit(
            self.redis, f"act:min:{user.id}", 20, 60, "Too many confirmations. Please wait."
        )
        p = await self.get(user, proposal_id)
        if p.status == "expired":
            raise ActionExpiredError("This request expired. Ask the assistant to prepare it again.")
        if p.status != "pending":
            raise ActionNotPendingError(f"This action is already {p.status.replace('_', ' ')}.")
        if confirmed_hash != p.args_hash:
            raise ActionChangedError("These details are out of date. Review the latest card.")
        if p.side_effect == "financial" and confirm_total != p.summary.get("total"):
            raise AmountMismatchError(
                f"Confirm the exact amount ({p.summary.get('total')}) to continue."
            )

        key = locks.conversation_lock_key(p.conversation_id)
        token = await locks.acquire(self.redis, key)
        if token is None:
            raise ConflictError("Wait for the current reply to finish, then confirm.")
        try:
            if not await self._transition(p, "executing", decided=True):
                await self.session.refresh(p)
                raise ActionNotPendingError(f"This action is already {p.status.replace('_', ' ')}.")
            await self.session.refresh(p)
            await self._execute(user, p)
            await self.session.commit()
        finally:
            await locks.release(self.redis, key, token)
        return p

    async def _execute(self, user: User, p: ActionProposal) -> None:
        tool = self.executor.registry.get(p.tool_name)
        if tool is None or tool.version != p.tool_version:
            await self._finish(
                p,
                "failed",
                "This action is no longer available. Nothing was done.",
                error_code="tool_unavailable",
                add_message=True,
            )
            return
        args = tool.input_model.model_validate(p.args)
        if args_hash(tool, args) != p.args_hash:  # stored row was tampered with
            log.error("proposal_hash_mismatch", proposal_id=str(p.id))
            await self._finish(
                p,
                "failed",
                "The stored details could not be verified. Nothing was done.",
                error_code="integrity_error",
                add_message=True,
            )
            return

        ctx = ToolContext(
            user.id, p.conversation_id, user.timezone, utcnow(), idempotency_key=str(p.id)
        )
        result, outcome = await self.executor.execute_confirmed(
            tool, args, ctx, call_id=f"proposal-{p.id}"
        )
        reference: str | None = None
        if outcome == "succeeded" and result.data is not None:
            described = tool.describe_outcome(result.data)
            text, reference = described.message, described.reference
        elif outcome == "failed":
            text = f"That didn't go through: {result.error} Nothing was done."
        else:
            text = (
                "I couldn't confirm whether this went through "
                f"({result.error}). Please don't try again yet: check with the provider first."
            )
        p.result = result.data
        if result.execution_id:
            p.execution_id = uuid.UUID(result.execution_id)
        await self._finish(
            p,
            _STATUS_FOR_OUTCOME[outcome],
            text,
            error_code=result.error_code,
            reference=reference,
            add_message=True,
        )
        log.info("action_executed", proposal_id=str(p.id), tool=p.tool_name, outcome=outcome)

    async def _transition(self, p: ActionProposal, to: str, *, decided: bool = True) -> bool:
        """Atomic pending -> `to`. False if someone else decided first or it expired."""
        now = utcnow()
        res = await self.session.execute(
            update(ActionProposal)
            .where(
                ActionProposal.id == p.id,
                ActionProposal.status == "pending",
                ActionProposal.expires_at > now,
            )
            .values(status=to, decided_at=now if decided else None)
            .returning(ActionProposal.id)
        )
        won = res.scalar_one_or_none() is not None
        await self.session.commit()
        return won

    async def _finish(
        self,
        p: ActionProposal,
        status: str,
        text: str,
        *,
        error_code: str | None = None,
        reference: str | None = None,
        add_message: bool = False,
    ) -> None:
        now = utcnow()
        p.status = status
        p.outcome_message = text
        p.error_code = error_code
        p.completed_at = now
        p.decided_at = p.decided_at or now
        await sync_proposal_block(self.session, p)
        if not add_message:
            return
        block: dict[str, Any] = {
            "type": "action_result",
            "proposal_id": str(p.id),
            "status": status,
            "title": p.summary.get("title"),
            "message": text,
            "reference": reference,
            "is_mock": p.is_mock,
        }
        content = f"**{p.summary.get('title')}**: {text}"
        if reference:
            content += f" Reference: `{reference}`."
        if p.is_mock:
            content += " _(Mock integration: nothing real happened.)_"
        self.session.add(
            Message(
                conversation_id=p.conversation_id,
                role="assistant",
                content=content,
                blocks=[block],
                meta={"kind": "action_outcome", "proposal_id": str(p.id)},
            )
        )
        conv = await self.session.get(Conversation, p.conversation_id)
        if conv is not None:
            conv.last_message_at = now
