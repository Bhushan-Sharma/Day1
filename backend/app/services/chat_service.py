"""Runs one chat turn: guards -> persist user message -> orchestrator -> persist reply.

Streaming protocol (Server-Sent Events), in order:
    user_message   {message}                  the stored user message
    status         {stage, domain?, tool?, label?}
                                              progress: "understanding", "answering",
                                              "using_tool" (with tool name + UI label)
    tool_result    {tool, label, ok, error_code, source, retrieved_at, cached, ...}
    block          {block}                    a data card (weather, exchange_rate, news) or
                                              an action_proposal confirmation card
    delta          {text}                     reply text, many times
    assistant_message {message}               the stored reply (complete or error)
    title          {conversation_id, title}   only when a new title was generated
    error          {code, detail}             only on failure
    done           {}
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi.encoders import jsonable_encoder
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.actions.proposals import link_proposals_to_message
from app.core import locks, rate_limit
from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.errors import AppError, ConflictError
from app.core.logging import get_logger
from app.db.models import Conversation, Message, User
from app.db.repositories.conversations import MessageRepository
from app.db.session import get_sessionmaker
from app.llm.gateway import LLMGateway
from app.llm.types import ChatMessage
from app.orchestrator.graph import Orchestrator, TurnContext, TurnResult
from app.orchestrator.prompts import TITLE_PROMPT
from app.schemas.conversation import MessageOut
from app.services.conversation_service import ConversationService

log = get_logger(__name__)

_HISTORY_MAX_MESSAGES = 50


class MessageTooLongError(AppError):
    status_code, code, title = 413, "message_too_long", "Message too long"


def sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(jsonable_encoder(data))}\n\n"


@dataclass
class PreparedTurn:
    user: User
    conversation: Conversation
    user_message: Message
    history: list[ChatMessage]
    lock_key: str
    lock_token: str


class HistoryItem(Protocol):
    @property
    def role(self) -> str: ...
    @property
    def content(self) -> str: ...
    @property
    def status(self) -> str: ...


def _trim_history(messages: Sequence[HistoryItem], budget_chars: int) -> list[ChatMessage]:
    usable = [m for m in messages if m.status != "error" and m.content.strip()]
    out: list[ChatMessage] = []
    used = 0
    for m in reversed(usable):  # newest first, stop when the budget is spent
        used += len(m.content)
        if used > budget_chars and out:
            break
        out.append(ChatMessage("user" if m.role == "user" else "assistant", m.content))
    out.reverse()
    # Models expect the history to start with a user turn.
    while out and out[0].role != "user":
        out.pop(0)
    return out


class ChatService:
    def __init__(self, session: AsyncSession, redis: Redis, gateway: LLMGateway):
        self.session = session
        self.redis = redis
        self.gateway = gateway

    async def prepare(self, user: User, conversation_id: uuid.UUID, content: str) -> PreparedTurn:
        """All checks that should fail with a normal HTTP error, before streaming starts."""
        settings = get_settings()
        conversation = await ConversationService(self.session).get(user, conversation_id)
        if len(content) > settings.max_message_chars:
            raise MessageTooLongError(
                f"Messages are limited to {settings.max_message_chars} characters."
            )
        self.gateway.require_configured()
        await rate_limit.hit(
            self.redis,
            f"msg:min:{user.id}",
            settings.rate_limit_messages_per_minute,
            60,
            "You're sending messages too quickly. Please wait a moment.",
        )
        await rate_limit.hit(
            self.redis,
            f"msg:day:{user.id}",
            settings.rate_limit_messages_per_day,
            86_400,
            "Daily message limit reached. Please come back tomorrow.",
        )

        lock_key = locks.conversation_lock_key(conversation.id)
        lock_token = await locks.acquire(self.redis, lock_key)
        if lock_token is None:
            raise ConflictError("A reply is already being generated in this conversation.")

        try:
            repo = MessageRepository(self.session)
            previous = await repo.for_conversation(conversation.id, limit=_HISTORY_MAX_MESSAGES)
            user_message = await repo.add(
                Message(conversation_id=conversation.id, role="user", content=content)
            )
            conversation.last_message_at = utcnow()
            await self.session.commit()
            await self.session.refresh(user_message)
        except BaseException:
            await self._release(lock_key, lock_token)
            raise
        return PreparedTurn(
            user,
            conversation,
            user_message,
            _trim_history(previous, settings.llm_history_char_budget),
            lock_key,
            lock_token,
        )

    async def stream(self, turn: PreparedTurn, orchestrator: Orchestrator) -> AsyncIterator[str]:
        result = TurnResult()
        ctx = TurnContext(
            history=turn.history,
            user_message=turn.user_message.content,
            timezone=turn.user.timezone,
            user_name=turn.user.name,
            now=utcnow(),
            user_id=turn.user.id,
            conversation_id=turn.conversation.id,
        )
        error: AppError | None = None
        saved = False
        try:
            yield sse("user_message", {"message": MessageOut.model_validate(turn.user_message)})
            try:
                async for event in orchestrator.run(turn.conversation.id, ctx, result):
                    yield sse(event["type"], {k: v for k, v in event.items() if k != "type"})
            except AppError as exc:
                error = exc
            except Exception:
                log.exception("chat_turn_failed", conversation_id=str(turn.conversation.id))
                error = AppError("Something went wrong while generating the reply.")

            status = "error" if error else "complete"
            reply = await self._save_reply(turn, result, status)
            saved = True
            yield sse("assistant_message", {"message": MessageOut.model_validate(reply)})
            if error:
                yield sse("error", {"code": error.code, "detail": error.detail})
            elif turn.conversation.title is None:
                title = await self._make_title(turn)
                yield sse("title", {"conversation_id": turn.conversation.id, "title": title})
            yield sse("done", {})
        finally:
            if not saved:
                # Client disconnected (or stop pressed) mid-stream: keep what was generated.
                await asyncio.shield(self._save_reply(turn, result, "interrupted"))
            await self._release(turn.lock_key, turn.lock_token)

    async def _save_reply(self, turn: PreparedTurn, result: TurnResult, status: str) -> Message:
        meta: dict[str, Any] = {
            "domain": result.triage.domain,
            "intent": result.triage.intent,
            "triage": result.triage.model_dump(),
            "provider": result.provider,
            "model": result.model,
            "usage": {
                "input_tokens": result.usage.input_tokens,
                "output_tokens": result.usage.output_tokens,
            },
            "latency_ms": result.latency_ms,
            "tools": result.tools,
        }
        # Typed UI blocks: data cards first, then which tools ran (provenance).
        block_list: list[dict[str, Any]] = list(result.blocks)
        if result.tools:
            block_list.append({"type": "tool_activity", "items": result.tools})
        blocks = jsonable_encoder(block_list) if block_list else None
        async with get_sessionmaker()() as session:
            message = Message(
                conversation_id=turn.conversation.id,
                role="assistant",
                content=result.reply,
                status=status,
                blocks=blocks,
                meta=jsonable_encoder(meta),
            )
            session.add(message)
            await session.flush()
            await link_proposals_to_message(
                session,
                [b["proposal_id"] for b in result.blocks if b.get("type") == "action_proposal"],
                message.id,
            )
            conv = await session.get(Conversation, turn.conversation.id)
            if conv is not None:
                conv.last_message_at = utcnow()
            await session.commit()
            await session.refresh(message)
        log.info(
            "chat_turn",
            conversation_id=str(turn.conversation.id),
            status=status,
            domain=result.triage.domain,
            provider=result.provider,
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
        )
        return message

    async def _make_title(self, turn: PreparedTurn) -> str:
        fallback = " ".join(turn.user_message.content.split()[:6])[:80] or "New chat"
        try:
            raw = await asyncio.wait_for(
                self.gateway.complete(
                    "fast",
                    [
                        ChatMessage("system", TITLE_PROMPT),
                        ChatMessage("user", turn.user_message.content[:500]),
                    ],
                ),
                timeout=15,
            )
            title = raw.strip().strip("\"'").strip()[:80] or fallback
        except Exception as exc:
            log.warning("title_failed", error=type(exc).__name__)
            title = fallback
        async with get_sessionmaker()() as session:
            conv = await session.get(Conversation, turn.conversation.id)
            if conv is not None and conv.title is None:
                conv.title = title
                await session.commit()
        return title

    async def _release(self, key: str, token: str) -> None:
        await locks.release(self.redis, key, token)
