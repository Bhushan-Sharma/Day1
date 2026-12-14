from dataclasses import dataclass, field
from typing import Any, Literal

LLMRole = Literal["chat", "fast"]
"""`chat` writes user-facing replies; `fast` does small internal jobs (triage, titles)."""

MessageRole = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class ToolCall:
    """A tool invocation requested by the model (not yet validated or executed)."""

    id: str
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class ChatMessage:
    role: MessageRole
    content: str
    # assistant messages that requested tools
    tool_calls: tuple[ToolCall, ...] = ()
    # tool messages: which call this result answers
    tool_call_id: str | None = None


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, other: "Usage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolCallsRequested:
    """Emitted once at the end of a model response that asked for tools."""

    calls: tuple[ToolCall, ...]
    text: str  # any text the model produced alongside the calls


@dataclass(frozen=True)
class Completed:
    provider: str
    model: str
    usage: Usage = field(default_factory=Usage)
    latency_ms: int = 0


StreamEvent = TextDelta | ToolCallsRequested | Completed
