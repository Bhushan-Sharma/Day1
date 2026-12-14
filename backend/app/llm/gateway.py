"""The single entry point for LLM calls.

- Providers are tried in order (primary, fallback, then any other configured provider).
- A streaming call falls back only if the provider fails *before* sending any text, so the
  user never sees two half-answers stitched together.
- No business logic (agents, workflows) depends on which provider answered.
"""

from collections.abc import AsyncIterator, Sequence
from functools import lru_cache
from typing import Any, TypeVar, get_args

from opentelemetry.trace import Span
from pydantic import BaseModel

from app.core.config import ProviderName, get_settings
from app.core.errors import ServiceUnavailableError
from app.core.logging import get_logger
from app.core.tracing import span, traced_stream
from app.llm.providers import ChatProvider, build_provider
from app.llm.types import (
    ChatMessage,
    Completed,
    LLMRole,
    StreamEvent,
    TextDelta,
    ToolCallsRequested,
    Usage,
)

log = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)


class LLMUnavailableError(ServiceUnavailableError):
    code = "llm_unavailable"
    title = "AI provider unavailable"


class LLMGateway:
    def __init__(self, providers: Sequence[ChatProvider]):
        self.providers = list(providers)

    @property
    def configured(self) -> bool:
        return bool(self.providers)

    def require_configured(self) -> None:
        if not self.providers:
            raise LLMUnavailableError(
                "No AI provider is configured. Set GEMINI_API_KEY, ANTHROPIC_API_KEY or "
                "OPENAI_API_KEY in backend/.env."
            )

    def stream(
        self,
        role: LLMRole,
        messages: list[ChatMessage],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Stream a reply. With `tools`, the model may end with a ToolCallsRequested event."""

        failed: list[str] = []

        def note(s: Span, event: StreamEvent) -> None:
            if failed:
                s.set_attribute("llm.failed_providers", failed)
            if isinstance(event, ToolCallsRequested):
                s.set_attribute("llm.tool_calls", len(event.calls))
            elif isinstance(event, Completed):
                s.set_attribute("llm.provider", event.provider)
                s.set_attribute("llm.model", event.model)
                s.set_attribute("llm.input_tokens", event.usage.input_tokens)
                s.set_attribute("llm.output_tokens", event.usage.output_tokens)

        return traced_stream(
            "llm.stream",
            self._stream(role, messages, tools, failed),
            note,
            attributes={"llm.role": role, "llm.tools_offered": len(tools or [])},
        )

    async def _stream(
        self,
        role: LLMRole,
        messages: list[ChatMessage],
        tools: list[dict[str, Any]] | None = None,
        failed: list[str] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        self.require_configured()
        last_error: Exception | None = None
        for provider in self.providers:
            sent_text = False
            try:
                async for event in provider.stream(role, messages, tools):
                    if not isinstance(event, Completed):
                        sent_text = True
                    yield event
                return
            except Exception as exc:
                last_error = exc
                if failed is not None:
                    failed.append(f"{provider.name}:{type(exc).__name__}")
                log.warning(
                    "llm_stream_failed",
                    provider=provider.name,
                    role=role,
                    error=type(exc).__name__,
                    detail=str(exc)[:300],
                    after_text=sent_text,
                )
                if sent_text:
                    break
        raise LLMUnavailableError(
            "The AI provider could not complete the request. Please try again."
        ) from last_error

    async def structured(
        self, role: LLMRole, messages: list[ChatMessage], schema: type[T]
    ) -> tuple[T, Usage, str]:
        """Return (parsed object, usage, provider name)."""
        with span("llm.structured", **{"llm.role": role, "llm.schema": schema.__name__}) as s:
            failed: list[str] = []
            try:
                parsed, usage, provider = await self._structured(role, messages, schema, failed)
            finally:
                if failed:
                    s.set_attribute("llm.failed_providers", failed)
            s.set_attribute("llm.provider", provider)
            s.set_attribute("llm.input_tokens", usage.input_tokens)
            s.set_attribute("llm.output_tokens", usage.output_tokens)
            return parsed, usage, provider

    async def _structured(
        self,
        role: LLMRole,
        messages: list[ChatMessage],
        schema: type[T],
        failed: list[str] | None = None,
    ) -> tuple[T, Usage, str]:
        self.require_configured()
        last_error: Exception | None = None
        for provider in self.providers:
            try:
                parsed, usage = await provider.structured(role, messages, schema)
                return parsed, usage, provider.name
            except Exception as exc:
                last_error = exc
                if failed is not None:
                    failed.append(f"{provider.name}:{type(exc).__name__}")
                log.warning(
                    "llm_structured_failed",
                    provider=provider.name,
                    schema=schema.__name__,
                    error=type(exc).__name__,
                    detail=str(exc)[:300],
                )
        raise LLMUnavailableError("The AI provider could not complete the request.") from last_error

    async def complete(self, role: LLMRole, messages: list[ChatMessage]) -> str:
        parts: list[str] = []
        async for event in self.stream(role, messages):
            if isinstance(event, TextDelta):
                parts.append(event.text)
        return "".join(parts)


@lru_cache
def get_llm_gateway() -> LLMGateway:
    settings = get_settings()
    if settings.llm_scripted:
        from app.llm.scripted import ScriptedProvider

        log.warning("llm_scripted_enabled", detail="test-only offline LLM")
        return LLMGateway([ScriptedProvider()])
    order: list[ProviderName] = [settings.llm_primary_provider]
    if settings.llm_fallback_provider:
        order.append(settings.llm_fallback_provider)
    order += [p for p in get_args(ProviderName) if p not in order]

    providers = [p for name in order if (p := build_provider(name, settings)) is not None]
    # Last resort: each provider's lighter model, after every provider's main model.
    providers += [light for p in providers if (light := p.lighter()) is not None]
    log.info("llm_providers", order=[p.name for p in providers])
    return LLMGateway(providers)
