"""The offline scripted LLM used by browser end-to-end tests."""

import pytest

from app.core.config import Settings
from app.llm.gateway import LLMGateway
from app.llm.scripted import ScriptedProvider
from tests.conftest import new_conversation, send


@pytest.fixture
def gateway() -> LLMGateway:
    return LLMGateway([ScriptedProvider()])


async def test_echo_reply_and_title(client, guest):
    cid = await new_conversation(client)
    _, events = await send(client, cid, "hello there")
    msg = next(d for e, d in events if e == "assistant_message")["message"]
    assert msg["content"] == "Scripted reply: hello there"
    title = next(d for e, d in events if e == "title")
    assert title["title"] == "Scripted: hello there"


async def test_calculator_round_trip(client, guest):
    cid = await new_conversation(client)
    _, events = await send(client, cid, "calculate 6*7")
    tool = next(d for e, d in events if e == "tool_result")
    assert tool["tool"] == "calculate" and tool["ok"] is True
    msg = next(d for e, d in events if e == "assistant_message")["message"]
    assert msg["content"] == "The result is 42."


def test_never_in_production():
    with pytest.raises(ValueError, match="LLM_SCRIPTED"):
        Settings(environment="production", llm_scripted=True)
