"""Playbooks are data: make sure they load, reference real tools, and cannot skip confirmation."""
from __future__ import annotations

import pytest

from playbook import Playbook, load_playbook, resolve_args
from tools import tool_names
from workflows import WORKFLOWS


@pytest.mark.parametrize("domain", ["clinic", "florist"])
def test_playbooks_load_and_reference_real_tools(domain):
    pb = load_playbook(domain)
    pb.validate_against(tool_names(domain), set(WORKFLOWS[domain].handlers))
    assert [s.type for s in pb.steps].count("confirm") == 1


def _minimal(steps):
    return Playbook.model_validate({
        "domain": "clinic", "name": "x", "slots": {}, "steps": steps})


def test_write_step_without_confirmation_is_rejected():
    pb = _minimal([{"id": "w", "type": "tool", "tool": "book_appointment", "write": True}])
    with pytest.raises(ValueError, match="confirm"):
        pb.validate_against(tool_names("clinic"), set())


def test_confirmation_must_come_before_the_write():
    pb = _minimal([
        {"id": "w", "type": "tool", "tool": "book_appointment", "write": True},
        {"id": "c", "type": "confirm", "for_step": "w"},
    ])
    with pytest.raises(ValueError, match="preceded"):
        pb.validate_against(tool_names("clinic"), set())


def test_unknown_tool_is_rejected():
    pb = _minimal([{"id": "t", "type": "tool", "tool": "nope"}, {"id": "c", "type": "confirm", "for_step": "t"}])
    with pytest.raises(ValueError, match="unknown tool"):
        pb.validate_against(tool_names("clinic"), set())


def test_arg_resolution_drops_missing_values():
    scope = {"slots": {"a": 1}, "results": {"p": {"id": "X"}}, "pending": {}}
    assert resolve_args({"x": "$slots.a", "y": "$results.p.id", "z": "$results.nope.id", "k": 7}, scope) == {"x": 1, "y": "X", "k": 7}
