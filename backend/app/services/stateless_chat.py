"""Chat that needs neither PostgreSQL nor a guest session.

Used by the frontend whenever saved chats are unavailable (database down). The browser
sends the conversation; the server streams a reply and stores nothing. Read-only tools
still work; side-effecting actions are never offered (confirming them needs the
database). Abuse guards still apply: per-IP rate limits in Redis, or in process memory
when Redis is down too.
"""

import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core import rate_limit
from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.errors import AppError, RateLimitedError
from app.core.logging import get_logger
from app.llm.gateway import LLMGateway
from app.orchestrator.graph import Orchestrator, TurnContext, TurnResult
from app.schemas.stateless import StatelessChatRequest
from app.services.chat_service import MessageTooLongError, _trim_history, sse

log = get_logger(__name__)


class _LocalLimiter:
    """Fixed-window counter used only while Redis is unreachable (single process)."""

    def __init__(self, max_keys: int = 10_000):
        self._hits: dict[str, tuple[float, int]] = {}
        self._max_keys = max_keys

    def hit(self, key: str, limit: int, window: int, message: str) -> None:
        now = time.monotonic()
        start, count = self._hits.get(key, (now, 0))
        if now - start >= window:
            start, count = now, 0
        if count >= limit:
            raise RateLimitedError(message, retry_after=max(1, int(window - (now - start))))
        if len(self._hits) >= self._max_keys:
            self._hits.clear()
        self._hits[key] = (start, count + 1)


_local = _LocalLimiter()


class InvalidConversationError(AppError):
    status_code, code, title = 422, "invalid_conversation", "Invalid conversation"


async def _limit(redis: Redis, key: str, limit: int, window: int, message: str) -> None:
    try:
        await rate_limit.hit(redis, key, limit, window, message)
    except RedisError:
        _local.hit(key, limit, window, message)


class StatelessChatService:
    def __init__(self, redis: Redis, gateway: LLMGateway):
        self.redis = redis
        self.gateway = gateway

    async def prepare(self, body: StatelessChatRequest, ip: str) -> TurnContext:
        settings = get_settings()
        last = body.messages[-1]
        if last.role != "user":
            raise InvalidConversationError("The last message must be from the user.")
        if len(last.content) > settings.max_message_chars:
            raise MessageTooLongError(
                f"Messages are limited to {settings.max_message_chars} characters."
            )
        if not last.content.strip():
            raise InvalidConversationError("The message is empty.")
        self.gateway.require_configured()
        await _limit(
            self.redis,
            f"stateless:min:{ip}",
            settings.rate_limit_messages_per_minute,
            60,
            "You're sending messages too quickly. Please wait a moment.",
        )
        await _limit(
            self.redis,
            f"stateless:day:{ip}",
            settings.rate_limit_messages_per_day,
            86_400,
            "Daily message limit reached. Please come back tomorrow.",
        )
        return TurnContext(
            history=_trim_history(body.messages[:-1], settings.llm_history_char_budget),
            user_message=last.content,
            timezone=body.timezone or "UTC",
            user_name=None,
            now=utcnow(),
        )

    async def stream(self, ctx: TurnContext, orchestrator: Orchestrator) -> AsyncIterator[str]:
        result = TurnResult()
        error: AppError | None = None
        try:
            async for event in orchestrator.run(uuid.uuid4(), ctx, result):
                yield sse(event["type"], {k: v for k, v in event.items() if k != "type"})
        except AppError as exc:
            error = exc
        except Exception:
            log.exception("stateless_turn_failed")
            error = AppError("Something went wrong while generating the reply.")

        blocks: list[dict[str, Any]] = list(result.blocks)
        if result.tools:
            blocks.append({"type": "tool_activity", "items": result.tools})
        message = {
            "id": str(uuid.uuid4()),
            "conversation_id": None,
            "role": "assistant",
            "content": result.reply,
            "status": "error" if error else "complete",
            "blocks": blocks or None,
            "created_at": utcnow().isoformat(),
        }
        yield sse("assistant_message", {"message": message, "saved": False})
        if error:
            yield sse("error", {"code": error.code, "detail": error.detail})
        yield sse("done", {})
        log.info(
            "stateless_chat_turn",
            status=message["status"],
            domain=result.triage.domain,
            provider=result.provider,
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
        )
