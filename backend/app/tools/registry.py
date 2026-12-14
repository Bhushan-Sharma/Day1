"""Central registry. Only tools registered here can ever be executed."""

import re
from collections.abc import Iterable

from app.core.config import Settings
from app.tools.base import AnyTool

_NAME = re.compile(r"^[a-z][a-z0-9_]{2,63}$")


class ToolRegistry:
    def __init__(self, tools: Iterable[AnyTool], settings: Settings):
        self._tools: dict[str, AnyTool] = {}
        for tool in tools:
            self.register(tool, settings)

    def register(self, tool: AnyTool, settings: Settings) -> None:
        if not _NAME.match(tool.name):
            raise ValueError(f"invalid tool name {tool.name!r}")
        if tool.name in self._tools:
            raise ValueError(f"duplicate tool name {tool.name!r}")
        if tool.is_mock and (settings.is_production or not settings.enable_mock_tools):
            return  # mocks are opt-in and never available in production
        if not tool.is_configured(settings):
            return  # missing credentials: the tool does not exist for the agent
        self._tools[tool.name] = tool

    def get(self, name: str) -> AnyTool | None:
        return self._tools.get(name)

    def all(self) -> list[AnyTool]:
        return sorted(self._tools.values(), key=lambda t: (t.domain, t.name))

    def for_names(self, names: Iterable[str]) -> list[AnyTool]:
        return [t for n in names if (t := self._tools.get(n)) is not None]
