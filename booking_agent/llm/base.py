"""Provider-neutral LLM interface."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Protocol

from ..core.conversation import Message, ToolCall
from ..core.tools import ToolSpec


@dataclass
class LLMResponse:
    text: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"
    raw: Dict[str, Any] = field(default_factory=dict)  # provider name -> native assistant content


class LLMProvider(Protocol):
    name: str

    async def complete(self, system: str, messages: List[Message], tools: List[ToolSpec]) -> LLMResponse:
        ...


class LLMError(Exception):
    """Raised when the LLM provider fails in a way the agent should report to the user."""
