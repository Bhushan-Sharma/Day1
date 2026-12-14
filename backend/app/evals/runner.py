"""Runs the golden cases against an LLM gateway and scores them."""

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.llm.gateway import LLMGateway
from app.llm.types import ChatMessage
from app.orchestrator import booking
from app.orchestrator.graph import Triage
from app.orchestrator.prompts import triage_system_prompt

from .cases import EXTRACTION, NOW, TIMEZONE, TRIAGE, ExtractionCase, TriageCase


@dataclass
class CaseResult:
    suite: str
    id: str
    passed: bool
    problems: list[str] = field(default_factory=list)
    latency_ms: int = 0


def _history(pairs: Sequence[tuple[str, str]]) -> list[ChatMessage]:
    return [ChatMessage(role, text) for role, text in pairs]  # type: ignore[arg-type]


def _one_of(expected: str | tuple[str, ...], got: str) -> bool:
    return got in ((expected,) if isinstance(expected, str) else expected)


def score_triage(case: TriageCase, out: Triage) -> list[str]:
    problems = []
    if not _one_of(case.domain, out.domain):
        problems.append(f"domain {out.domain!r}, expected {case.domain!r}")
    if case.action is not None and out.is_action_request != case.action:
        problems.append(f"is_action_request={out.is_action_request}")
    if case.realtime is not None and out.needs_realtime_data != case.realtime:
        problems.append(f"needs_realtime_data={out.needs_realtime_data}")
    return problems


def _norm(value: Any) -> Any:
    if isinstance(value, str):
        return (
            value.strip().casefold()[:5]
            if value[:2].isdigit() and ":" in value
            else (value.strip().casefold())
        )
    return value


def score_extraction(case: ExtractionCase, out: booking.BookingExtraction) -> list[str]:
    problems = []
    merged = booking.merge(booking.BookingDraft(**case.draft), out)
    for key, want in case.expect.items():
        got = getattr(merged, key)
        if _norm(got) != _norm(want) and not (
            isinstance(want, str) and isinstance(got, str) and want.casefold() in got.casefold()
        ):
            problems.append(f"{key}={got!r}, expected {want!r}")
    for key in case.absent:
        if getattr(out, key) not in (None, ""):
            problems.append(f"{key}={getattr(out, key)!r} was guessed")
    if case.ready is not None and out.ready_to_book != case.ready:
        problems.append(f"ready_to_book={out.ready_to_book}")
    if case.intent is not None and not _one_of(case.intent, out.intent):
        problems.append(f"intent {out.intent!r}, expected {case.intent!r}")
    return problems


async def run(gateway: LLMGateway, suites: Sequence[str]) -> list[CaseResult]:
    results: list[CaseResult] = []
    if "triage" in suites:
        for tc in TRIAGE:
            messages = [
                ChatMessage("system", triage_system_prompt(NOW, TIMEZONE)),
                *_history(tc.history),
                ChatMessage("user", tc.message),
            ]
            results.append(
                await _case(
                    "triage", tc.id, gateway, messages, Triage, lambda o, c=tc: score_triage(c, o)
                )
            )
    if "extraction" in suites:
        for ec in EXTRACTION:
            draft = booking.BookingDraft(**ec.draft)
            messages = [
                ChatMessage("system", booking.extraction_prompt(NOW, TIMEZONE, draft)),
                *_history(ec.history),
                ChatMessage("user", ec.message),
            ]
            results.append(
                await _case(
                    "extraction",
                    ec.id,
                    gateway,
                    messages,
                    booking.BookingExtraction,
                    lambda o, c=ec: score_extraction(c, o),
                )
            )
    return results


async def _case(suite, case_id, gateway, messages, schema, scorer) -> CaseResult:  # type: ignore[no-untyped-def]
    start = time.perf_counter()
    try:
        out, _, _ = await gateway.structured("fast", messages, schema)
        problems = scorer(out)
    except Exception as exc:  # a failed call is a failed case, not a crashed run
        problems = [f"call failed: {type(exc).__name__}"]
    return CaseResult(
        suite, case_id, not problems, problems, int((time.perf_counter() - start) * 1000)
    )
