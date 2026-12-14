"""Human-in-the-loop gate: sensitive tool calls are blocked until a human approves."""
from __future__ import annotations

from typing import Callable

from strands.hooks import BeforeToolCallEvent, HookProvider, HookRegistry

from .tools import SENSITIVE_TOOLS


class ApprovalHook(HookProvider):
    def __init__(self, approver: Callable[[str, dict], bool]):
        self.approver = approver

    def register_hooks(self, registry: HookRegistry, **kwargs) -> None:
        registry.add_callback(BeforeToolCallEvent, self.check)

    def check(self, event: BeforeToolCallEvent) -> None:
        name = event.tool_use["name"]
        if name in SENSITIVE_TOOLS and not self.approver(name, event.tool_use["input"]):
            event.cancel_tool = "The customer did not approve this action. Do not retry; ask what they want instead."


def cli_approver(name: str, args: dict) -> bool:
    print(f"\n  [approval needed] {name} {args}")
    return input("  Approve? (y/N): ").strip().lower() == "y"
