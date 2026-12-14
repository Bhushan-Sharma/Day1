"""Deterministic stand-in LLM for browser end-to-end tests (LLM_SCRIPTED=true).

No network, no cost, same answer every run. Refused in production (see Settings).
- Routing: keyword based ("clinic" -> healthcare, "table" -> restaurant, else general).
- "calculate <expression>": calls the real calculator tool, then reports its result.
- Anything else: replies "Scripted reply: <message>", streamed word by word.
"""

import json
import re
from collections.abc import AsyncIterator
from typing import Any, TypeVar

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

T = TypeVar("T", bound=BaseModel)

_CALC = re.compile(r"^\s*calculate\s+(.+?)\s*$", re.I)


def _last_user(messages: list[ChatMessage]) -> str:
    return next((m.content for m in reversed(messages) if m.role == "user"), "")


class ScriptedProvider:
    name = "scripted"

    def model_name(self, role: LLMRole) -> str:
        return f"scripted-{role}"

    async def stream(
        self,
        role: LLMRole,
        messages: list[ChatMessage],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        text = self._reply(messages, tools)
        if isinstance(text, ToolCallsRequested):
            yield text
        else:
            for i, word in enumerate(text.split(" ")):
                yield TextDelta(word if i == 0 else " " + word)
        yield Completed(self.name, self.model_name(role), Usage(10, 5), 1)

    def _reply(
        self, messages: list[ChatMessage], tools: list[dict[str, Any]] | None
    ) -> str | ToolCallsRequested:
        system = messages[0].content if messages and messages[0].role == "system" else ""
        user = _last_user(messages)
        if "title" in system.casefold() and not tools:
            words = re.findall(r"[A-Za-z0-9*]+", user)[:4]
            return "Scripted: " + " ".join(words) if words else "Scripted chat"
        tool_results = [m for m in messages if m.role == "tool"]
        offered = {t.get("name") or t.get("function", {}).get("name") for t in tools or []}
        match = _CALC.match(user)
        if match and "calculate" in offered and not tool_results:
            return ToolCallsRequested(
                (ToolCall("scripted-1", "calculate", {"expression": match.group(1)}),), ""
            )
        if tool_results:
            found = re.search(r'"result"\s*:\s*"?([^",}]+)', tool_results[-1].content)
            return f"The result is {found.group(1) if found else 'unavailable'}."
        return f"Scripted reply: {user}"

    async def structured(
        self, role: LLMRole, messages: list[ChatMessage], schema: type[T]
    ) -> tuple[T, Usage]:
        user = _last_user(messages).casefold()
        if schema.__name__ == "Triage":
            domain = (
                "healthcare_appointment"
                if re.search(r"clinic|doctor", user)
                else "restaurant_booking"
                if re.search(r"\btable\b|restaurant", user)
                else "general"
            )
            data: dict[str, Any] = {
                "domain": domain,
                "intent": "scripted",
                "needs_realtime_data": False,
                "is_action_request": False,
                "confidence": 1.0,
            }
        else:  # BookingExtraction and any other schema: nothing extracted
            data = {"intent": "other", "ready_to_book": False}
        return schema.model_validate(json.loads(json.dumps(data))), Usage(5, 2)
