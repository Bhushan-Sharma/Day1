"""Chat keeps working when PostgreSQL (and even Redis) is unreachable."""

import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.db.session as db_session
from app.core.config import Settings, get_settings
from app.core.errors import RateLimitedError
from app.db import availability
from app.llm.types import ToolCall
from app.orchestrator.graph import Orchestrator, Triage
from app.services import stateless_chat
from app.tools.catalog import all_tools
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry
from tests.conftest import parse_sse

DEAD_DB = "postgresql+asyncpg://uap:uap@127.0.0.1:1/uap"


@pytest.fixture(autouse=True)
def reset_circuit():
    availability.mark_up()
    yield
    availability.mark_up()


@pytest.fixture
def app(app, gateway, registry, executor):
    from langgraph.checkpoint.memory import InMemorySaver  # noqa: F401

    app.state.stateless_orchestrator = Orchestrator(
        gateway, None, registry, executor, allow_actions=False
    )
    return app


@pytest.fixture
def database_down(app, monkeypatch, gateway, registry):
    dead = async_sessionmaker(create_async_engine(DEAD_DB, connect_args={"timeout": 2}))
    monkeypatch.setattr(db_session, "get_sessionmaker", lambda: dead)
    executor = ToolExecutor(registry, dead, __import__("app.db.redis").db.redis.get_redis())
    app.state.stateless_orchestrator = Orchestrator(
        gateway, None, registry, executor, allow_actions=False
    )
    return dead


async def chat(client, messages, **extra):
    resp = await client.post(
        "/api/v1/chat/stateless", json={"messages": messages, "timezone": "Asia/Kolkata", **extra}
    )
    return resp, (parse_sse(resp.text) if resp.status_code == 200 else [])


async def test_works_without_a_session_and_uses_browser_history(client, fake):
    fake.reply = "Sure, Goa in winter is lovely."
    resp, events = await chat(
        client,
        [
            {"role": "user", "content": "Plan a trip"},
            {"role": "assistant", "content": "Where to?"},
            {"role": "user", "content": "Goa"},
        ],
    )
    assert resp.status_code == 200
    msg = next(d for e, d in events if e == "assistant_message")
    assert msg["saved"] is False and msg["message"]["content"] == "Sure, Goa in winter is lovely."
    assert msg["message"]["conversation_id"] is None
    sent = fake.chat_calls()[0].messages
    assert [(m.role, m.content) for m in sent[1:]] == [
        ("user", "Plan a trip"),
        ("assistant", "Where to?"),
        ("user", "Goa"),
    ]
    assert "user_message" not in [e for e, _ in events] and "title" not in [e for e, _ in events]


async def test_rejects_bad_conversations(client):
    resp, _ = await chat(client, [{"role": "assistant", "content": "hi"}])
    assert resp.status_code == 422 and resp.json()["code"] == "invalid_conversation"
    resp, _ = await chat(client, [{"role": "user", "content": "x" * 4001}])
    assert resp.status_code == 413
    resp, _ = await chat(client, [])
    assert resp.status_code == 422


async def test_database_down_session_is_503_but_chat_answers_with_tools(
    client, fake, database_down
):
    resp = await client.post("/api/v1/session", json={})
    assert resp.status_code == 503 and resp.json()["code"] == "database_unavailable"
    assert availability.recently_down()

    fake.script = [[ToolCall("t1", "get_current_time", {"timezone": "Asia/Tokyo"})], "It's late."]
    resp, events = await chat(client, [{"role": "user", "content": "time in tokyo"}])
    assert resp.status_code == 200
    result = next(d for e, d in events if e == "tool_result")
    assert result["ok"] is True and result["execution_id"] is None  # audit skipped
    msg = next(d for e, d in events if e == "assistant_message")["message"]
    assert msg["content"] == "It's late." and msg["blocks"][0]["type"] == "tool_activity"


async def test_stateless_chat_never_offers_actions(client, fake, gateway, executor):
    reg = ToolRegistry(all_tools(), Settings(enable_mock_tools=True))
    orch = Orchestrator(gateway, None, reg, executor, allow_actions=False)
    client._transport.app.state.stateless_orchestrator = orch  # type: ignore[attr-defined]
    fake.triage = Triage(
        domain="restaurant_booking",
        intent="book",
        needs_realtime_data=False,
        is_action_request=True,
        confidence=0.9,
    )
    from app.orchestrator.booking import BookingExtraction

    fake.extraction = BookingExtraction(
        intent="book",
        ready_to_book=True,
        restaurant_name="X",
        city="Pune",
        date="2026-12-20",
        time="20:00",
        party_size=2,
        guest_name="A",
    )
    _, events = await chat(client, [{"role": "user", "content": "book a table"}])
    offered = fake.chat_calls()[0].tool_names
    assert "search_restaurants" in offered and "book_restaurant_table" not in offered
    assert "not connected for real restaurants" in fake.chat_calls()[0].messages[0].content
    assert not [e for e, _ in events if e in ("block", "tool_result")]


async def test_rate_limit_falls_back_to_memory_when_redis_is_down(monkeypatch):
    monkeypatch.setattr(stateless_chat, "_local", stateless_chat._LocalLimiter())
    dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.5)
    for _ in range(3):
        await stateless_chat._limit(dead, "k", 3, 60, "slow down")
    with pytest.raises(RateLimitedError):
        await stateless_chat._limit(dead, "k", 3, 60, "slow down")
    await dead.aclose()


def test_unavailable_error_detection():
    assert availability.is_unavailable_error(ConnectionRefusedError(111, "refused"))
    wrapped = RuntimeError("outer")
    wrapped.__cause__ = OSError("Network is unreachable")
    assert availability.is_unavailable_error(wrapped)
    assert not availability.is_unavailable_error(ValueError("nope"))
    assert not availability.is_unavailable_error(KeyError("x"))


def test_settings_untouched():
    assert get_settings().enable_mock_tools is False


async def test_redis_down_session_is_503_so_the_ui_switches_to_stateless(app, client):
    from app.db.redis import get_redis

    dead = Redis.from_url("redis://localhost:1/0", socket_connect_timeout=1)
    app.dependency_overrides[get_redis] = lambda: dead
    try:
        resp = await client.post("/api/v1/session", json={})
    finally:
        app.dependency_overrides.pop(get_redis, None)
        await dead.aclose()
    assert resp.status_code == 503 and resp.json()["code"] == "database_unavailable"
