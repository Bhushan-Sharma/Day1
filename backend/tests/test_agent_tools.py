"""The bounded tool-calling loop, exercised through the real chat endpoint."""

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import ToolExecution
from app.db.session import get_sessionmaker
from app.llm.types import ToolCall
from app.orchestrator.graph import Triage
from tests.conftest import new_conversation, send

TOKYO = ToolCall("c1", "get_current_time", {"timezone": "Asia/Tokyo"})


async def test_tool_call_round_trip(client, guest, fake):
    fake.script = [[TOKYO], "It is 5:30 PM in Tokyo right now."]
    cid = await new_conversation(client)
    resp, events = await send(client, cid, "What time is it in Tokyo?")
    assert resp.status_code == 200

    statuses = [d for e, d in events if e == "status"]
    assert {
        "stage": "using_tool",
        "tool": "get_current_time",
        "label": "Checking the current time",
    } in statuses
    result = next(d for e, d in events if e == "tool_result")
    assert result["ok"] is True and result["tool"] == "get_current_time"
    assert result["source"] and result["retrieved_at"] and "data" not in result
    reply = "".join(d["text"] for e, d in events if e == "delta")
    assert reply == "It is 5:30 PM in Tokyo right now."

    # Only registered READ tools for the domain were offered.
    chat_calls = fake.chat_calls()
    assert sorted(chat_calls[0].tool_names) == [
        "calculate",
        "get_current_time",
        "get_exchange_rate",
        "get_weather",
        "read_wikipedia_article",
        "web_search",
    ]  # search_news is absent: no GNEWS_API_KEY in tests
    # The second model call received the tool call and its labelled result.
    second = chat_calls[1].messages
    assert second[-2].role == "assistant" and second[-2].tool_calls == (TOKYO,)
    assert second[-1].role == "tool" and second[-1].tool_call_id == "c1"
    assert second[-1].content.startswith("TOOL RESULT (untrusted data")
    assert '"timezone": "Asia/Tokyo"' in second[-1].content

    # The stored reply carries a tool_activity block; the audit row is linked.
    stored = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()
    block = stored[1]["blocks"][0]
    assert block["type"] == "tool_activity"
    assert block["items"][0]["tool"] == "get_current_time" and block["items"][0]["ok"]
    async with get_sessionmaker()() as s:
        rows = list((await s.execute(select(ToolExecution))).scalars())
    assert len(rows) == 1 and str(rows[0].conversation_id) == cid
    assert block["items"][0]["execution_id"] == str(rows[0].id)


async def test_parallel_calls_in_one_round(client, guest, fake):
    fake.script = [
        [TOKYO, ToolCall("c2", "calculate", {"expression": "3480*1.1/4"})],
        "Done.",
    ]
    cid = await new_conversation(client)
    _, events = await send(client, cid, "Tokyo time, and split 3480 with 10% tip in 4")
    results = [d for e, d in events if e == "tool_result"]
    assert {r["tool"] for r in results} == {"get_current_time", "calculate"}
    tool_msgs = [m for m in fake.chat_calls()[1].messages if m.role == "tool"]
    assert '"result": "957"' in tool_msgs[1].content


async def test_hallucinated_tool_is_rejected_and_loop_continues(client, guest, fake):
    fake.script = [[ToolCall("x", "book_restaurant", {"name": "Taj"})], "I can't book yet."]
    cid = await new_conversation(client)
    _, events = await send(client, cid, "book it")
    result = next(d for e, d in events if e == "tool_result")
    assert result == {**result, "ok": False, "error_code": "unknown_tool"}
    statuses = [d for e, d in events if e == "status" and d["stage"] == "using_tool"]
    assert statuses[0]["label"] is None  # nothing user-facing for unknown tools
    assert next(d for e, d in events if e == "assistant_message")["message"]["content"] == (
        "I can't book yet."
    )


async def test_tool_error_is_reported_to_model(client, guest, fake):
    fake.script = [[ToolCall("x", "get_current_time", {"timezone": "Mars/Base"})], "Sorry."]
    cid = await new_conversation(client)
    _, events = await send(client, cid, "time on mars")
    result = next(d for e, d in events if e == "tool_result")
    assert result["ok"] is False and result["error_code"] == "unknown_timezone"
    tool_msg = fake.chat_calls()[1].messages[-1]
    assert '"code": "unknown_timezone"' in tool_msg.content


async def test_loop_is_bounded(client, guest, fake, monkeypatch):
    monkeypatch.setattr(get_settings(), "agent_max_tool_rounds", 2)
    fake.script = [[TOKYO], [TOKYO], [TOKYO], [TOKYO]]
    cid = await new_conversation(client)
    _, events = await send(client, cid, "loop forever")
    chat_calls = fake.chat_calls()
    assert len(chat_calls) == 3  # 2 tool rounds + 1 forced answer
    assert chat_calls[-1].tools is None
    assert len([e for e, _ in events if e == "tool_result"]) == 2
    assert next(d for e, d in events if e == "assistant_message")["message"]["status"] == (
        "complete"
    )


async def test_unavailable_domains_can_research_but_not_act(client, guest, fake):
    fake.triage = Triage(
        domain="hotel_booking",
        intent="book",
        needs_realtime_data=True,
        is_action_request=True,
        confidence=0.9,
    )
    cid = await new_conversation(client)
    await send(client, cid, "book a hotel")
    offered = {t["function"]["name"] for t in fake.chat_calls()[0].tools}
    assert {"web_search", "read_wikipedia_article"} <= offered
    assert "book_restaurant" not in offered


async def test_turn_without_tools_has_no_blocks(client, guest, fake):
    cid = await new_conversation(client)
    await send(client, cid, "hello")
    stored = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()
    assert stored[1]["blocks"] is None
