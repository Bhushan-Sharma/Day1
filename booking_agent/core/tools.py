"""Tool Registry.

Every tool is registered with the business environment it belongs to
("clinic", "flourish" or "shared"). The registry exposes - and will execute -
only the tools of the session's active environment, so clinic tools can never
run in a Flourish session and vice-versa, even if the LLM asks for them.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from .conversation import Session, ToolCall, ToolEvent, ToolResult
from .runtime import Clock

log = logging.getLogger(__name__)

Handler = Callable[[Dict[str, Any], "ToolContext"], Awaitable[Dict[str, Any]]]


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: Dict[str, Any]


@dataclass
class Tool:
    name: str
    description: str
    input_schema: Dict[str, Any]
    handler: Handler
    environment: str  # "clinic" | "flourish" | "shared"
    # Shared tools may be restricted to certain runtime modes:
    available: Optional[Callable[[Session], bool]] = None

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.input_schema)


@dataclass
class ToolContext:
    session: Session
    clock: Clock
    clients: Dict[str, Any] = field(default_factory=dict)  # environment -> API client


def ok(data: Any = None, **extra: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {"ok": True}
    if data is not None:
        out["data"] = data
    out.update(extra)
    return out


def fail(code: str, message: str, retryable: bool = False, **extra: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {"ok": False, "error": {"code": code, "message": message, "retryable": retryable}}
    out.update(extra)
    return out


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: Dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool {tool.name!r} already registered")
        self._tools[tool.name] = tool

    def register_all(self, tools: List[Tool]) -> None:
        for t in tools:
            self.register(t)

    def all_names(self) -> List[str]:
        return list(self._tools)

    def tools_for(self, session: Session) -> List[Tool]:
        env = session.runtime.active_environment
        out = []
        for tool in self._tools.values():
            if tool.environment == "shared":
                if tool.available is None or tool.available(session):
                    out.append(tool)
            elif env is not None and tool.environment == env:
                out.append(tool)
        return out

    def specs_for(self, session: Session) -> List[ToolSpec]:
        return [t.spec() for t in self.tools_for(session)]

    async def execute(self, call: ToolCall, ctx: ToolContext) -> ToolResult:
        allowed = {t.name: t for t in self.tools_for(ctx.session)}
        tool = allowed.get(call.name)
        if tool is None:
            if call.name in self._tools:
                result = fail(
                    "tool_not_available",
                    f"'{call.name}' belongs to the '{self._tools[call.name].environment}' environment and is "
                    f"not available while the active environment is "
                    f"'{ctx.session.runtime.active_environment}'.",
                )
            else:
                result = fail("unknown_tool", f"No tool named '{call.name}'.")
        else:
            try:
                result = await tool.handler(call.arguments or {}, ctx)
            except Exception as exc:  # never let a tool crash the conversation
                log.exception("Tool %s failed", call.name)
                result = fail("tool_exception", f"Internal error while running {call.name}: {exc}", retryable=True)

        ctx.session.tool_events.append(
            ToolEvent(ctx.session.turn, call.name, call.arguments, bool(result.get("ok")), result)
        )
        return ToolResult(
            tool_call_id=call.id,
            name=call.name,
            content=json.dumps(result, default=str),
            is_error=not result.get("ok", False),
        )
