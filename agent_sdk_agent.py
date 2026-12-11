"""Simple agent built on the Claude Agent SDK (runs locally via Claude Code).

Usage:
    python agent_sdk_agent.py                 # interactive chat
    python agent_sdk_agent.py "your task"     # run one task and exit

The agent has two custom tools (calculate, current_time) plus file tools,
and works inside ./workspace. Shell commands need your y/N approval.
"""

import ast
import asyncio
import operator
import sys
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    PermissionResultAllow,
    PermissionResultDeny,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
    create_sdk_mcp_server,
    tool,
)

WORKSPACE = Path(__file__).with_name("workspace")

# ---------- Custom tools ----------

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _safe_eval(node):
    """Evaluate plain arithmetic only - no names, calls or attributes."""
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError("only numbers and + - * / // % ** are allowed")


@tool("calculate", "Evaluate an arithmetic expression, e.g. '2340 * 0.175 + 12**2'.",
      {"expression": str})
async def calculate(args):
    try:
        value = _safe_eval(ast.parse(args["expression"], mode="eval"))
        return {"content": [{"type": "text", "text": str(value)}]}
    except Exception as error:
        return {"content": [{"type": "text", "text": f"Error: {error}"}], "is_error": True}


@tool("current_time", "Get the current local date and time.", {})
async def current_time(args):
    return {"content": [{"type": "text", "text": datetime.now().isoformat(timespec="seconds")}]}


tools_server = create_sdk_mcp_server(name="tools", tools=[calculate, current_time])

# ---------- Permissions: ask before running shell commands ----------

AUTO_ALLOWED = {
    "mcp__tools__calculate", "mcp__tools__current_time",
    "Read", "Write", "Edit", "Glob", "Grep",
}


async def can_use_tool(tool_name, tool_input, context):
    if tool_name in AUTO_ALLOWED:
        return PermissionResultAllow()
    if tool_name == "Bash" and sys.stdin.isatty():
        print(f"\n[approval needed] Bash: {tool_input.get('command')}")
        if input("Allow? [y/N] ").strip().lower() in ("y", "yes"):
            return PermissionResultAllow()
    return PermissionResultDeny(message=f"{tool_name} was not approved by the user.")


# ---------- Agent loop ----------

def make_options() -> ClaudeAgentOptions:
    WORKSPACE.mkdir(exist_ok=True)
    return ClaudeAgentOptions(
        model="claude-opus-5-5",
        system_prompt=(
            "You are a helpful assistant that gets tasks done. Use the calculate "
            "tool for any arithmetic instead of doing it in your head. Work in the "
            "current directory. Plan briefly, use tools, check results, then give "
            "a short final answer."
        ),
        mcp_servers={"tools": tools_server},
        tools=["Read", "Write", "Edit", "Glob", "Grep", "Bash"],
        can_use_tool=can_use_tool,
        cwd=str(WORKSPACE),
        setting_sources=[],  # don't load the user's Claude Code settings/CLAUDE.md
        max_turns=20,
    )


async def run_task(client: ClaudeSDKClient, task: str) -> None:
    await client.query(task)
    async for message in client.receive_response():
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    print(block.text, flush=True)
                elif isinstance(block, ToolUseBlock):
                    print(f"  -> tool: {block.name} {block.input}", flush=True)
        elif isinstance(message, ResultMessage):
            cost = f"${message.total_cost_usd:.4f}" if message.total_cost_usd else "n/a"
            print(f"[done: {message.subtype}, turns={message.num_turns}, cost={cost}]")


async def main() -> None:
    async with ClaudeSDKClient(options=make_options()) as client:
        if len(sys.argv) > 1:
            await run_task(client, " ".join(sys.argv[1:]))
            return
        print("Agent ready. Type a task, or 'exit' to quit.")
        while True:
            try:
                task = input("you> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if task.lower() in ("exit", "quit"):
                break
            if task:
                await run_task(client, task)


if __name__ == "__main__":
    asyncio.run(main())
