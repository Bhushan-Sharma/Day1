from httpx import AsyncClient

from app.core.config import get_settings
from app.llm.gateway import LLMGateway, get_llm_gateway
from app.orchestrator.graph import Triage
from tests.conftest import new_conversation, send
from tests.fakes import FakeProvider


async def test_full_turn_streams_and_persists(client: AsyncClient, guest: dict, fake: FakeProvider):
    cid = await new_conversation(client)
    resp, events = await send(client, cid, "Hi there")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")

    names = [e for e, _ in events]
    assert names[0] == "user_message"
    assert names[-1] == "done"
    assert "status" in names and "delta" in names
    reply = "".join(d["text"] for e, d in events if e == "delta")
    assert reply == fake.reply

    final = next(d for e, d in events if e == "assistant_message")["message"]
    assert final["content"] == fake.reply and final["status"] == "complete"
    title = next(d for e, d in events if e == "title")
    assert title["title"] == fake.title

    stored = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()
    assert [(m["role"], m["content"]) for m in stored] == [
        ("user", "Hi there"),
        ("assistant", fake.reply),
    ]
    conv = (await client.get(f"/api/v1/conversations/{cid}")).json()
    assert conv["title"] == fake.title


async def test_multi_turn_history_reaches_the_model(client: AsyncClient, guest: dict, fake):
    cid = await new_conversation(client)
    await send(client, cid, "I want dinner in Chandigarh")
    fake.reply = "For how many people?"
    await send(client, cid, "Two of us")

    last_chat = fake.chat_calls()[-1].messages
    contents = [(m.role, m.content) for m in last_chat[1:]]  # skip system prompt
    assert contents == [
        ("user", "I want dinner in Chandigarh"),
        ("assistant", "Hello! How can I help?"),
        ("user", "Two of us"),
    ]
    # The triage call also sees the conversation so far.
    triage_call = next(c for c in reversed(fake.calls) if c.schema == "Triage")
    assert ("user", "I want dinner in Chandigarh") in [
        (m.role, m.content) for m in triage_call.messages
    ]


async def test_system_prompt_has_user_time_and_honesty_rules(client, guest, fake):
    cid = await new_conversation(client)
    await send(client, cid, "hello")
    system = fake.chat_calls()[0].messages[0]
    assert system.role == "system"
    assert "Asia/Kolkata" in system.content
    assert "Never claim you booked" in system.content


async def test_unavailable_capability_routes_to_honest_answer(client, guest, fake):
    fake.triage = Triage(
        domain="hotel_booking",
        intent="book_hotel",
        needs_realtime_data=True,
        is_action_request=True,
        confidence=0.95,
    )
    cid = await new_conversation(client)
    _, events = await send(client, cid, "Book a hotel in Goa for Friday")
    statuses = [d for e, d in events if e == "status"]
    assert {"stage": "answering", "domain": "hotel_booking"} in statuses
    system = fake.chat_calls()[0].messages[0].content
    assert "not available yet" in system and "hotel_booking" in system

    stored = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()
    assert stored[1]["status"] == "complete"


async def test_unknown_domain_from_model_falls_back_to_general(client, guest, fake):
    fake.triage = Triage(
        domain="time_travel",
        intent="x",
        needs_realtime_data=False,
        is_action_request=False,
        confidence=0.5,
    )
    cid = await new_conversation(client)
    _, events = await send(client, cid, "hello")
    assert {"stage": "answering", "domain": "general"} in [d for e, d in events if e == "status"]


async def test_triage_failure_still_answers(client, guest, fake):
    fake.fail_structured = True
    cid = await new_conversation(client)
    _, events = await send(client, cid, "hello")
    assert next(d for e, d in events if e == "assistant_message")["message"]["status"] == "complete"


async def test_provider_failure_is_reported_and_kept_out_of_history(client, guest, fake):
    cid = await new_conversation(client)
    fake.fail_stream = True
    resp, events = await send(client, cid, "first")
    assert resp.status_code == 200
    err = next(d for e, d in events if e == "error")
    assert err["code"] == "llm_unavailable"
    failed = next(d for e, d in events if e == "assistant_message")["message"]
    assert failed["status"] == "error"

    fake.fail_stream = False
    await send(client, cid, "second")
    history = [(m.role, m.content) for m in fake.chat_calls()[-1].messages[1:]]
    assert history == [("user", "first"), ("user", "second")]


async def test_fallback_provider_used_before_any_text(app, client, guest):
    broken = FakeProvider(name="primary", fail_stream=True)
    backup = FakeProvider(name="backup", reply="From backup")
    gw = LLMGateway([broken, backup])
    app.dependency_overrides[get_llm_gateway] = lambda: gw
    app.state.orchestrator.gateway = gw
    cid = await new_conversation(client)
    _, events = await send(client, cid, "hello")
    assert "".join(d["text"] for e, d in events if e == "delta") == "From backup"


async def test_no_provider_configured_is_503_before_streaming(app, client, guest):
    app.dependency_overrides[get_llm_gateway] = lambda: LLMGateway([])
    cid = await new_conversation(client)
    resp, _ = await send(client, cid, "hello")
    assert resp.status_code == 503
    assert resp.json()["code"] == "llm_unavailable"
    assert (await client.get(f"/api/v1/conversations/{cid}/messages")).json() == []


async def test_message_too_long(client, guest, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_message_chars", 10)
    cid = await new_conversation(client)
    resp, _ = await send(client, cid, "x" * 11)
    assert resp.status_code == 413


async def test_concurrent_reply_is_rejected(client, guest):
    from app.db.redis import get_redis

    cid = await new_conversation(client)
    await get_redis().set(f"lock:conversation:{cid}", "someone-else", ex=30)
    resp, _ = await send(client, cid, "hello")
    assert resp.status_code == 409


async def test_lock_released_after_turn(client, guest):
    cid = await new_conversation(client)
    for _ in range(2):
        resp, _ = await send(client, cid, "hello")
        assert resp.status_code == 200


async def test_rate_limit_per_minute(client, guest, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_messages_per_minute", 2)
    cid = await new_conversation(client)
    for _ in range(2):
        assert (await send(client, cid, "hi"))[0].status_code == 200
    resp, _ = await send(client, cid, "hi")
    assert resp.status_code == 429
    assert resp.json()["code"] == "rate_limited"


async def test_checkpoint_persists_workflow_state(app, client, guest):
    cid = await new_conversation(client)
    await send(client, cid, "one")
    await send(client, cid, "two")
    state = await app.state.orchestrator.graph.aget_state({"configurable": {"thread_id": cid}})
    assert state.values["turn_count"] == 2
    assert state.values["triage"]["domain"] == "general"
