"""General-purpose tools: calculator, clock, workspace files."""

from __future__ import annotations

import ast
import operator
import os
from datetime import datetime, timezone
from pathlib import Path

from llm import tool_spec

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _safe_eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError("Only numbers and + - * / // % ** are allowed")


def calculator(expression: str) -> str:
    return str(_safe_eval(ast.parse(expression, mode="eval")))


def get_current_time() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


WORKSPACE = Path(os.environ.get("AGENT_WORKSPACE", "workspace")).resolve()


def _ws_path(name: str) -> Path:
    path = (WORKSPACE / name).resolve()
    if WORKSPACE not in path.parents:
        raise ValueError("Path must stay inside the agent workspace")
    return path


def read_file(path: str) -> str:
    return _ws_path(path).read_text(encoding="utf-8")


def write_file(path: str, content: str) -> str:
    p = _ws_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to {path}"


TOOL_FUNCS = {
    "calculator": calculator,
    "get_current_time": get_current_time,
    "read_file": read_file,
    "write_file": write_file,
}

TOOL_SPECS = [
    tool_spec("calculator", "Evaluate an arithmetic expression, e.g. '(3.5 + 2) * 4 ** 2'.",
              {"expression": {"type": "string"}}, ["expression"]),
    tool_spec("get_current_time", "Get the current local date and time (ISO 8601).", {}, []),
    tool_spec("read_file", "Read a text file from the agent's workspace folder.",
              {"path": {"type": "string", "description": "Path relative to the workspace"}}, ["path"]),
    tool_spec("write_file", "Create or overwrite a text file in the agent's workspace folder.",
              {"path": {"type": "string", "description": "Path relative to the workspace"},
               "content": {"type": "string"}}, ["path", "content"]),
]

SYSTEM_PROMPT = (
    "You are a helpful general-purpose assistant. Use the available tools when they "
    "help (calculator for arithmetic, clock for dates/times, files for local notes). "
    "Be concise and say so when you are unsure."
)
