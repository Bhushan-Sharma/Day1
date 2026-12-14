"""Provider adapters. Each wraps a LangChain chat model per role behind `ChatProvider`,
so the rest of the app never imports a vendor SDK."""

import time
from collections.abc import AsyncIterator
from typing import Any, Protocol, TypeVar, cast

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    ToolMessage,
)
from langchain_core.messages import SystemMessage as LCSystemMessage
from pydantic import BaseModel

from app.core.config import ProviderName, Settings
from app.llm.types import (
    ChatMessage,
    Completed,
    LLMRole,
    StreamEvent,
    TextDelta,
    ToolCall,
    ToolCallsRequested,
    Usage,
)

T = TypeVar("T", bound=BaseModel)


class ChatProvider(Protocol):
    name: str

    def model_name(self, role: LLMRole) -> str: ...

    def stream(
        self,
        role: LLMRole,
        messages: list[ChatMessage],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[StreamEvent]: ...

    async def structured(
        self, role: LLMRole, messages: list[ChatMessage], schema: type[T]
    ) -> tuple[T, Usage]: ...


def _to_langchain(messages: list[ChatMessage]) -> list[BaseMessage]:
    out: list[BaseMessage] = []
    for m in messages:
        if m.role == "system":
            out.append(LCSystemMessage(m.content))
        elif m.role == "user":
            out.append(HumanMessage(m.content))
        elif m.role == "tool":
            out.append(ToolMessage(m.content, tool_call_id=m.tool_call_id or ""))
        else:
            out.append(
                AIMessage(
                    m.content,
                    tool_calls=[
                        {"id": c.id, "name": c.name, "args": c.args, "type": "tool_call"}
                        for c in m.tool_calls
                    ],
                )
            )
    return out


def _usage(message: AIMessage | AIMessageChunk | None) -> Usage:
    meta = getattr(message, "usage_metadata", None) or {}
    return Usage(int(meta.get("input_tokens", 0)), int(meta.get("output_tokens", 0)))


class LangChainProvider:
    def __init__(self, name: str, models: dict[LLMRole, BaseChatModel], names: dict[LLMRole, str]):
        self.name = name
        self._models = models
        self._names = names

    def model_name(self, role: LLMRole) -> str:
        return self._names[role]

    def lighter(self) -> "LangChainProvider | None":
        """Same provider answering chat with its fast model: a last resort when the main
        model is overloaded (e.g. 503 "high demand"). None if both models are the same."""
        if self._names["chat"] == self._names["fast"]:
            return None
        return LangChainProvider(
            f"{self.name}-light",
            {"chat": self._models["fast"], "fast": self._models["fast"]},
            {"chat": self._names["fast"], "fast": self._names["fast"]},
        )

    async def stream(
        self,
        role: LLMRole,
        messages: list[ChatMessage],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        start = time.perf_counter()
        usage = Usage()
        model: Any = self._models[role]
        if tools:
            model = model.bind_tools(tools)
        aggregate: AIMessageChunk | None = None
        texts: list[str] = []
        async for chunk in model.astream(_to_langchain(messages)):
            chunk_usage = _usage(chunk)
            # Providers report usage either once at the end or cumulatively; keep the max.
            usage.input_tokens = max(usage.input_tokens, chunk_usage.input_tokens)
            usage.output_tokens = max(usage.output_tokens, chunk_usage.output_tokens)
            if tools:
                aggregate = chunk if aggregate is None else aggregate + chunk
            text = chunk.text
            if text:
                texts.append(text)
                yield TextDelta(text)
        if aggregate is not None and aggregate.tool_calls:
            yield ToolCallsRequested(
                tuple(
                    ToolCall(
                        id=c.get("id") or f"call_{i}", name=c["name"], args=c.get("args") or {}
                    )
                    for i, c in enumerate(aggregate.tool_calls)
                ),
                "".join(texts),
            )
        yield Completed(
            self.name,
            self._names[role],
            usage,
            int((time.perf_counter() - start) * 1000),
        )

    async def structured(
        self, role: LLMRole, messages: list[ChatMessage], schema: type[T]
    ) -> tuple[T, Usage]:
        runnable = self._models[role].with_structured_output(schema, include_raw=True)
        result = cast(dict[str, Any], await runnable.ainvoke(_to_langchain(messages)))
        if result.get("parsing_error") or result.get("parsed") is None:
            raise ValueError(f"structured output did not match {schema.__name__}")
        return cast(T, result["parsed"]), _usage(result.get("raw"))


def build_provider(name: ProviderName, settings: Settings) -> LangChainProvider | None:
    """Return the provider if its API key is configured, else None."""
    common: dict[str, Any] = {
        "max_retries": settings.llm_max_retries,
        "timeout": settings.llm_timeout_seconds,
    }
    names: dict[LLMRole, str]
    models: dict[LLMRole, BaseChatModel] = {}

    if name == "gemini":
        if not settings.gemini_api_key:
            return None
        from langchain_google_genai import ChatGoogleGenerativeAI

        names = {"chat": settings.gemini_chat_model, "fast": settings.gemini_fast_model}
        for role, model in names.items():
            models[role] = ChatGoogleGenerativeAI(
                model=model,
                google_api_key=settings.gemini_api_key,
                max_output_tokens=settings.llm_max_output_tokens,
                **common,
            )
    elif name == "anthropic":
        if not settings.anthropic_api_key:
            return None
        from langchain_anthropic import ChatAnthropic

        names = {"chat": settings.anthropic_chat_model, "fast": settings.anthropic_fast_model}
        for role, model in names.items():
            models[role] = ChatAnthropic(
                model=model,
                api_key=settings.anthropic_api_key,
                max_tokens=settings.llm_max_output_tokens,
                stream_usage=True,
                **common,
            )
    else:
        if not settings.openai_api_key:
            return None
        from langchain_openai import ChatOpenAI

        names = {"chat": settings.openai_chat_model, "fast": settings.openai_fast_model}
        for role, model in names.items():
            models[role] = ChatOpenAI(
                model=model,
                api_key=settings.openai_api_key,
                max_completion_tokens=settings.llm_max_output_tokens,
                stream_usage=True,
                **common,
            )
    return LangChainProvider(name, models, names)
