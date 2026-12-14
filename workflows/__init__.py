"""Workflow registry. To add a business domain: add a playbook JSON, a tools module
(registered in tools/__init__.py) and a BaseWorkflow subclass, then register it here."""
from __future__ import annotations

from workflows.base import BaseWorkflow, Work
from workflows.clinic import ClinicWorkflow
from workflows.florist import FloristWorkflow

WORKFLOWS: dict[str, BaseWorkflow] = {}


def register_workflow(wf: BaseWorkflow) -> None:
    WORKFLOWS[wf.domain] = wf


register_workflow(ClinicWorkflow())
register_workflow(FloristWorkflow())

__all__ = ["WORKFLOWS", "BaseWorkflow", "Work", "register_workflow"]
