"""Scripted LLM provider for tests. Never used outside the test suite."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from pydantic import BaseModel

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
from app.orchestrator.booking import BookingExtraction
from app.orchestrator.graph import Triage


@dataclass
class Call:
    role: LLMRole
    messages: list[ChatMessage]
    schema: str | None = None
    tools: list[dict] | None = None

    @property
    def tool_names(self) -> list[str]:
        return [t["function"]["name"] for t in self.tools or []]


@dataclass
class FakeProvider:
    name: str = "fake"
    reply: str = "Hello! How can I help?"
    title: str = "Friendly Greeting"
    triage: Triage = field(
        default_factory=lambda: Triage(
            domain="general",
            intent="chat",
            needs_realtime_data=False,
            is_action_request=False,
            confidence=0.9,
        )
    )
    fail_stream: bool = False
    fail_after_text: bool = False
    fail_structured: bool = False
    # Scripted chat rounds: a str is a text reply, a list of ToolCall is a tool request.
    # When empty, `reply` is used.
    script: list[str | list[ToolCall]] = field(default_factory=list)
    # Restaurant booking extraction: one per turn from `extractions`, else `extraction`.
    extraction: BookingExtraction = field(
        default_factory=lambda: BookingExtraction(intent="other", ready_to_book=False)
    )
    extractions: list[BookingExtraction | Exception] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)

    def model_name(self, role: LLMRole) -> str:
        return f"{self.name}-{role}"

    async def stream(
        self, role: LLMRole, messages: list[ChatMessage], tools=None
    ) -> AsyncIterator[StreamEvent]:
        self.calls.append(Call(role, list(messages), tools=tools))
        if self.fail_stream:
            raise RuntimeError("provider down")
        step = self.script.pop(0) if role == "chat" and self.script else None
        if isinstance(step, list):
            if tools:
                yield ToolCallsRequested(tuple(step), "")
                yield Completed(self.name, self.model_name(role), Usage(10, 5), 3)
                return
            step = None  # tools not offered: the model must answer in text
        text = self.title if role == "fast" else (step if step is not None else self.reply)
        for i, word in enumerate(text.split(" ")):
            yield TextDelta(word if i == 0 else " " + word)
            if self.fail_after_text:
                raise RuntimeError("connection reset")
        yield Completed(self.name, self.model_name(role), Usage(10, 5), 3)

    async def structured(self, role, messages, schema: type[BaseModel]):
        self.calls.append(Call(role, messages, schema.__name__))
        if self.fail_structured:
            raise ValueError("bad json")
        if schema is BookingExtraction:
            step = self.extractions.pop(0) if self.extractions else self.extraction
            if isinstance(step, Exception):
                raise step
            return step, Usage(3, 1)
        assert schema is Triage
        return self.triage, Usage(4, 2)

    def chat_calls(self) -> list[Call]:
        return [c for c in self.calls if c.role == "chat"]
