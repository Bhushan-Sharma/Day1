"""Tool registry. Tools are grouped per domain so a clinic conversation can never
call a florist tool (and vice versa). Add a domain with ``register_domain``."""
from __future__ import annotations

import logging
from typing import Any

from langchain_core.tools import BaseTool
from pydantic import ValidationError

from tools.base import INTERNAL, INVALID_INPUT, fail
from tools.clinic_tools import CLINIC_TOOLS
from tools.florist_tools import FLORIST_TOOLS

log = logging.getLogger("tools")

DOMAIN_TOOLS: dict[str, dict[str, BaseTool]] = {}


def register_domain(domain: str, tools: list[BaseTool]) -> None:
    DOMAIN_TOOLS[domain] = {t.name: t for t in tools}


register_domain("clinic", CLINIC_TOOLS)
register_domain("florist", FLORIST_TOOLS)


def tool_names(domain: str) -> set[str]:
    return set(DOMAIN_TOOLS.get(domain, {}))


def run_tool(domain: str, name: str, args: dict[str, Any]) -> dict:
    """Execute a domain tool and ALWAYS return the standard result envelope."""
    tool = DOMAIN_TOOLS.get(domain, {}).get(name)
    if tool is None:
        return fail(INTERNAL, f"Unknown tool '{name}' for domain '{domain}'.")
    log.info("tool call %s.%s args=%s", domain, name, args)
    try:
        result = tool.invoke(args)
    except ValidationError as exc:
        first = exc.errors()[0]
        field = str(first["loc"][0]) if first.get("loc") else None
        result = fail(INVALID_INPUT, f"Invalid value for '{field}': {first['msg']}", field=field)
    except Exception as exc:  # noqa: BLE001
        log.exception("tool %s raised", name)
        result = fail(INTERNAL, "Tool invocation failed.", reason=str(exc))
    log.info("tool result %s ok=%s error=%s", name, result["ok"], (result.get("error") or {}).get("type"))
    return result
