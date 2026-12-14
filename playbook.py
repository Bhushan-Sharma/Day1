"""Playbook loading and validation.

A playbook is a JSON description of a domain workflow: the slots to collect
(with prompts), the ordered steps (collect / tool / select / confirm / validate /
respond), and the user-facing message templates. The agent *reads* it and
follows it -- domain behaviour is data, not code, wherever possible.
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from config import PLAYBOOK_DIR

log = logging.getLogger("playbook")


class SlotDef(BaseModel):
    from_intent: str | None = None      # IntentResult field that fills this slot
    validator: str = "text"
    label: str = ""
    prompt: str
    optional: bool = False
    invalidates: list[str] = Field(default_factory=list)  # results dropped when this slot changes


class FallbackCall(BaseModel):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    extract: str | None = None


class Step(BaseModel):
    id: str
    type: Literal["understand", "collect", "tool", "select", "confirm", "validate", "respond"]
    description: str = ""
    slots: list[str] = Field(default_factory=list)       # collect
    skip_if_result: str | None = None
    tool: str | None = None                              # tool / validate
    args: dict[str, Any] = Field(default_factory=dict)
    store: str | None = None
    extract: str | None = None                           # key of tool `data` to store (default: all of data)
    write: bool = False
    use_pending: bool = False                            # execute exactly the confirmed args
    on_not_found: FallbackCall | None = None
    handler: str | None = None                           # select
    for_step: str | None = None                          # confirm

    @model_validator(mode="after")
    def _check(self) -> "Step":
        if self.type in ("tool", "validate") and not self.tool:
            raise ValueError(f"step '{self.id}' needs a tool")
        if self.type == "select" and not self.handler:
            raise ValueError(f"step '{self.id}' needs a handler")
        if self.type == "confirm" and not self.for_step:
            raise ValueError(f"step '{self.id}' needs for_step")
        return self


class Playbook(BaseModel):
    domain: str
    name: str
    version: str = "1.0"
    description: str = ""
    slots: dict[str, SlotDef]
    steps: list[Step]
    messages: dict[str, str] = Field(default_factory=dict)

    def step(self, step_id: str) -> Step:
        for s in self.steps:
            if s.id == step_id:
                return s
        raise KeyError(step_id)

    def validate_against(self, tool_names: set[str], handlers: set[str]) -> None:
        ids = [s.id for s in self.steps]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{self.domain}: duplicate step ids")
        for s in self.steps:
            for slot in s.slots:
                if slot not in self.slots:
                    raise ValueError(f"{self.domain}.{s.id}: unknown slot '{slot}'")
            if s.tool and s.tool not in tool_names:
                raise ValueError(f"{self.domain}.{s.id}: unknown tool '{s.tool}'")
            if s.on_not_found and s.on_not_found.tool not in tool_names:
                raise ValueError(f"{self.domain}.{s.id}: unknown fallback tool '{s.on_not_found.tool}'")
            if s.handler and s.handler not in handlers:
                raise ValueError(f"{self.domain}.{s.id}: unknown handler '{s.handler}'")
            if s.for_step and s.for_step not in ids:
                raise ValueError(f"{self.domain}.{s.id}: unknown for_step '{s.for_step}'")
        if not any(s.type == "confirm" for s in self.steps):
            raise ValueError(f"{self.domain}: playbook has no confirm step (writes must be confirmed)")
        for s in self.steps:
            if s.write:
                conf = [c for c in self.steps if c.type == "confirm" and c.for_step == s.id]
                if not conf or ids.index(conf[0].id) > ids.index(s.id):
                    raise ValueError(f"{self.domain}.{s.id}: write step must be preceded by its confirm step")


@lru_cache(maxsize=None)
def load_playbook(domain: str) -> Playbook:
    path = PLAYBOOK_DIR / f"{domain}.json"
    with open(path, encoding="utf-8") as fh:
        pb = Playbook.model_validate(json.load(fh))
    log.info("loaded playbook %s v%s (%d steps)", pb.domain, pb.version, len(pb.steps))
    return pb


# ----------------------------------------------------------- arg templating
def lookup(path: str, scope: dict[str, Any]) -> Any:
    """Resolve '$results.patient.id' style references (missing -> None)."""
    cur: Any = scope
    for part in path.lstrip("$").split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
        if cur is None:
            return None
    return cur


def resolve_args(template: dict[str, Any], scope: dict[str, Any]) -> dict[str, Any]:
    """Resolve '$...' references; arguments that resolve to None are dropped."""
    out: dict[str, Any] = {}
    for key, val in template.items():
        if isinstance(val, str) and val.startswith("$"):
            val = lookup(val, scope)
        if val is not None:
            out[key] = val
    return out


def safe_format(template: str, **values: Any) -> str:
    class _Default(dict):
        def __missing__(self, key: str) -> str:
            return ""

    return template.format_map(_Default(values))
