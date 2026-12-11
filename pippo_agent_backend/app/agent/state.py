from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    message: str
    intent: str
    tool: str | None
    arguments: dict[str, Any]
    tool_output: dict[str, Any]
    response: str
