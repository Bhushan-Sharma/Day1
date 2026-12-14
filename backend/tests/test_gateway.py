import pytest

from app.llm.gateway import LLMGateway, LLMUnavailableError
from app.llm.types import ChatMessage, Completed, TextDelta
from app.orchestrator.graph import Triage
from app.services.chat_service import _trim_history
from tests.fakes import FakeProvider

MSGS = [ChatMessage("user", "hi")]


async def collect(gw: LLMGateway):
    return [e async for e in gw.stream("chat", MSGS)]


async def test_stream_uses_first_provider():
    events = await collect(LLMGateway([FakeProvider(reply="a b")]))
    assert [e.text for e in events if isinstance(e, TextDelta)] == ["a", " b"]
    assert isinstance(events[-1], Completed) and events[-1].provider == "fake"


async def test_stream_falls_back_only_before_text():
    events = await collect(
        LLMGateway([FakeProvider(name="p", fail_stream=True), FakeProvider(name="b")])
    )
    assert events[-1].provider == "b"

    gw = LLMGateway([FakeProvider(name="p", fail_after_text=True), FakeProvider(name="b")])
    with pytest.raises(LLMUnavailableError):
        await collect(gw)


async def test_structured_falls_back():
    gw = LLMGateway([FakeProvider(name="p", fail_structured=True), FakeProvider(name="b")])
    parsed, _, provider = await gw.structured("fast", MSGS, Triage)
    assert provider == "b" and parsed.domain == "general"


async def test_no_providers():
    with pytest.raises(LLMUnavailableError):
        await collect(LLMGateway([]))


def test_history_trimming_keeps_newest_and_starts_with_user():
    from app.db.models import Message

    msgs = [
        Message(role="user", content="a" * 50, status="complete"),
        Message(role="assistant", content="b" * 50, status="complete"),
        Message(role="user", content="c" * 50, status="complete"),
        Message(role="assistant", content="boom", status="error"),
        Message(role="assistant", content="d" * 50, status="complete"),
    ]
    out = _trim_history(msgs, budget_chars=120)
    assert [m.content[0] for m in out] == ["c", "d"]


def test_overloaded_main_model_falls_back_to_the_lighter_one():
    from app.core.config import Settings
    from app.llm.providers import build_provider

    settings = Settings(gemini_api_key="x" * 12, gemini_chat_model="big", gemini_fast_model="small")
    provider = build_provider("gemini", settings)
    assert provider is not None
    light = provider.lighter()
    assert light is not None and light.name == "gemini-light"
    assert light.model_name("chat") == "small" == light.model_name("fast")
    same = build_provider(
        "gemini", Settings(gemini_api_key="x" * 12, gemini_chat_model="m", gemini_fast_model="m")
    )
    assert same is not None and same.lighter() is None
