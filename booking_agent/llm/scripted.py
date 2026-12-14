"""Deterministic scripted provider for tests and offline demos.

A script is a list of steps. Each step is either an ``LLMResponse`` or a callable
``(system, messages, tools) -> LLMResponse`` so a step can read the *real* tool
results from the conversation (e.g. pick the first slot actually returned by
the backend) instead of hard-coding data.
"""
from __future__ import annotations

import itertools
import json
from typing import Any, Callable, Dict, List, Optional, Union

from ..core.conversation import Message, ToolCall
from ..core.tools import ToolSpec
from .base import LLMResponse

Step = Union[LLMResponse, Callable[[str, List[Message], List[ToolSpec]], LLMResponse]]
_ids = itertools.count(1)


def say(text: str) -> LLMResponse:
    return LLMResponse(text=text)


def call(name: str, text: str = "", **arguments: Any) -> LLMResponse:
    return LLMResponse(text=text, tool_calls=[ToolCall(id=f"call_{next(_ids)}", name=name, arguments=arguments)])


def last_tool_result(messages: List[Message], name: Optional[str] = None) -> Dict[str, Any]:
    for m in reversed(messages):
        if m.role == "tool":
            for r in reversed(m.tool_results):
                if name is None or r.name == name:
                    return json.loads(r.content)
    raise AssertionError(f"no tool result{' for ' + name if name else ''} in conversation")


class ScriptedLLM:
    name = "scripted"

    def __init__(self, steps: Optional[List[Step]] = None):
        self.steps: List[Step] = list(steps or [])
        self.calls: List[Dict[str, Any]] = []  # what the agent sent, for assertions

    def add(self, *steps: Step) -> "ScriptedLLM":
        self.steps.extend(steps)
        return self

    async def complete(self, system: str, messages: List[Message], tools: List[ToolSpec]) -> LLMResponse:
        self.calls.append({"system": system, "tools": [t.name for t in tools], "n_messages": len(messages)})
        if not self.steps:
            raise AssertionError("ScriptedLLM ran out of steps")
        step = self.steps.pop(0)
        return step(system, messages, tools) if callable(step) else step
