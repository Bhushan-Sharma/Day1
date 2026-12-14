"""Provider adapters, checked against the SDKs' real response types (no network)."""

import pytest
from anthropic.types.beta import BetaMessage

from booking_agent.core.conversation import Message, ToolCall, ToolResult
from booking_agent.core.tools import ToolSpec
from booking_agent.llm.anthropic_provider import FALLBACK_BETA, AnthropicProvider

TOOLS = [ToolSpec("get_clinic_providers", "List providers", {"type": "object", "properties": {}})]


class _Recorder:
    def __init__(self, response):
        self.response = response
        self.kwargs = None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        return self.response


class FakeAnthropic:
    def __init__(self, response):
        self.beta = type("B", (), {})()
        self.beta.messages = _Recorder(response)
        self.messages = _Recorder(response)


def _message(content, stop_reason="tool_use"):
    return BetaMessage.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-5",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 5},
        }
    )


async def test_anthropic_request_shape_and_thinking_replay():
    response = _message(
        [
            {"type": "thinking", "thinking": "", "signature": "sig-abc"},
            {"type": "text", "text": "Let me check."},
            {"type": "tool_use", "id": "toolu_1", "name": "get_clinic_providers", "input": {"name_query": "Smith"}},
        ]
    )
    fake = FakeAnthropic(response)
    provider = AnthropicProvider(client=fake)
    history = [Message(role="user", text="Dr Smith?", context="<turn_context>x</turn_context>")]
    out = await provider.complete("SYSTEM", history, TOOLS)

    sent = fake.beta.messages.kwargs
    assert sent["model"] == "claude-opus-5-5"
    assert sent["thinking"] == {"type": "adaptive"}
    assert sent["output_config"] == {"effort": "medium"}
    assert sent["betas"] == [FALLBACK_BETA] and sent["fallbacks"] == "default"
    assert sent["tools"][0]["input_schema"] == {"type": "object", "properties": {}}
    assert sent["messages"][0]["content"][0]["text"].startswith("<turn_context>")

    assert out.text == "Let me check."
    assert out.tool_calls[0].arguments == {"name_query": "Smith"}

    # Next request replays the assistant turn unchanged (thinking signature intact) + tool_result.
    history.append(Message(role="assistant", text=out.text, tool_calls=out.tool_calls, raw=out.raw))
    history.append(Message(role="tool", tool_results=[ToolResult("toolu_1", "get_clinic_providers", '{"ok": true}')]))
    api = provider._to_api_messages(history)
    assert api[1]["content"][0] == {"type": "thinking", "thinking": "", "signature": "sig-abc"}
    assert api[2]["content"][0]["type"] == "tool_result" and api[2]["content"][0]["tool_use_id"] == "toolu_1"


async def test_anthropic_refusal_is_handled_and_fallbacks_can_be_disabled():
    fake = FakeAnthropic(_message([], stop_reason="refusal"))
    provider = AnthropicProvider(client=fake, fallbacks="off")
    out = await provider.complete("S", [Message(role="user", text="x")], [])
    assert out.stop_reason == "refusal" and out.tool_calls == []
    assert fake.messages.kwargs is not None and fake.beta.messages.kwargs is None


def test_openai_message_conversion():
    pytest.importorskip("openai")
    from booking_agent.llm.openai_provider import OpenAIProvider

    provider = OpenAIProvider(client=object())
    msgs = provider._to_api_messages(
        "SYS",
        [
            Message(role="user", text="hi", context="<ctx/>"),
            Message(role="assistant", text="", tool_calls=[ToolCall("c1", "get_clinic_providers", {"a": 1})]),
            Message(role="tool", tool_results=[ToolResult("c1", "get_clinic_providers", "{}")]),
        ],
    )
    assert msgs[0] == {"role": "system", "content": "SYS"}
    assert msgs[1]["content"] == "<ctx/>\n\nhi"
    assert msgs[2]["tool_calls"][0]["function"]["arguments"] == '{"a": 1}'
    assert msgs[3] == {"role": "tool", "tool_call_id": "c1", "content": "{}"}


def test_grok_and_groq_use_openai_compatible_endpoints(monkeypatch):
    pytest.importorskip("openai")
    from booking_agent.config import Settings
    from booking_agent.factory import build_llm

    monkeypatch.setenv("XAI_API_KEY", "xai-test")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    grok = build_llm(Settings(llm_provider="grok"))
    groq = build_llm(Settings(llm_provider="groq"))
    assert str(grok.client.base_url).startswith("https://api.x.ai/v1") and grok.model == "grok-4"
    assert str(groq.client.base_url).startswith("https://api.groq.com/openai/v1")


async def test_missing_grok_key_fails_the_turn_not_startup(monkeypatch, container):
    pytest.importorskip("openai")
    from booking_agent.config import Settings
    from booking_agent.factory import build_llm

    monkeypatch.delenv("XAI_API_KEY", raising=False)
    container.agent.llm = build_llm(Settings(llm_provider="grok"))  # must not raise
    session = container.sessions.create("clinic")
    reply = await container.agent.handle_message(session, "hi")
    assert "Nothing has been booked" in reply.text
