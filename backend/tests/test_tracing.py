"""Tracing: span structure for a chat turn, and no user content in spans."""

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.llm.types import ToolCall
from tests.conftest import new_conversation, send

_exporter = InMemorySpanExporter()


@pytest.fixture(scope="module", autouse=True)
def provider():
    current = trace.get_tracer_provider()
    if not isinstance(current, TracerProvider):  # the global provider can be set only once
        current = TracerProvider()
        trace.set_tracer_provider(current)
    current.add_span_processor(SimpleSpanProcessor(_exporter))
    yield


@pytest.fixture(autouse=True)
def clean():
    _exporter.clear()


SECRET_TEXT = "my private question 12345"


async def test_chat_turn_spans(client, guest, fake):
    fake.script = [[ToolCall("c1", "calculate", {"expression": "12345 * 2"})], "24690"]
    cid = await new_conversation(client)
    resp, _ = await send(client, cid, SECRET_TEXT)
    spans = {s.name: s for s in _exporter.get_finished_spans()}
    request = spans["POST /api/v1/conversations/{conversation_id}/messages"]
    turn, tool = spans["chat.turn"], spans["tool.execute"]
    assert {"llm.structured", "llm.stream"} <= set(spans)
    # One trace: request -> turn -> tool/LLM calls.
    assert turn.parent.span_id == request.context.span_id
    assert tool.context.trace_id == request.context.trace_id
    assert spans["llm.stream"].context.trace_id == request.context.trace_id
    assert tool.attributes["tool.name"] == "calculate" and tool.attributes["tool.ok"] is True
    assert request.attributes["http.response.status_code"] == 200
    # The request span covers the whole streamed reply.
    assert request.end_time >= turn.end_time
    assert resp.headers["x-trace-id"] == format(request.context.trace_id, "032x")

    # Metadata only: no message text or tool arguments anywhere in spans.
    for s in _exporter.get_finished_spans():
        for value in s.attributes.values():
            assert SECRET_TEXT not in str(value) and "12345 * 2" not in str(value)


async def test_failed_tool_marks_span_error(client, guest, fake):
    fake.script = [[ToolCall("x", "no_such_tool", {})], "ok"]
    cid = await new_conversation(client)
    await send(client, cid, "hi")
    tool = next(s for s in _exporter.get_finished_spans() if s.name == "tool.execute")
    assert tool.status.status_code.name == "ERROR" and tool.attributes["tool.ok"] is False


def test_tracing_stays_off_without_endpoint():
    from app.core.config import Settings
    from app.core.tracing import setup_tracing

    assert setup_tracing(Settings(otel_exporter_otlp_endpoint=None)) is False


async def test_provider_fallbacks_are_visible_on_spans():
    from app.llm.gateway import LLMGateway
    from app.llm.types import ChatMessage
    from app.orchestrator.graph import Triage
    from tests.fakes import FakeProvider

    msgs = [ChatMessage("user", "hi")]
    gw = LLMGateway(
        [
            FakeProvider(name="main", fail_stream=True, fail_structured=True),
            FakeProvider(name="light"),
        ]
    )
    _ = [e async for e in gw.stream("chat", msgs)]
    await gw.structured("fast", msgs, Triage)
    spans = {s.name: s for s in _exporter.get_finished_spans()}
    expected = {"llm.stream": "main:RuntimeError", "llm.structured": "main:ValueError"}
    for name, failure in expected.items():
        assert spans[name].attributes["llm.failed_providers"] == (failure,)
        assert spans[name].attributes["llm.provider"] == "light"
