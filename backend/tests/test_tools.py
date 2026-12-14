import asyncio
from datetime import UTC, datetime

import pytest
from pydantic import BaseModel
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db.models import ToolExecution
from app.db.redis import get_redis
from app.db.session import get_sessionmaker
from app.llm.types import ToolCall
from app.tools.base import SideEffect, Tool, ToolContext, ToolError
from app.tools.builtin.calculator import evaluate
from app.tools.builtin.clock import CurrentTimeInput, CurrentTimeTool
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry

NOW = datetime(2026, 12, 11, 8, 30, tzinfo=UTC)
CTX = ToolContext(user_id=None, conversation_id=None, timezone="UTC", now=NOW)


class EchoIn(BaseModel):
    city: str
    secret: str = "s"


class EchoOut(BaseModel):
    city: str
    temp_c: float


class EchoTool(Tool[EchoIn, EchoOut]):
    """Configurable test double."""

    name = "echo_weather"
    description = "test"
    domain = "test"
    input_model = EchoIn
    output_model = EchoOut
    activity_label = "Echoing"
    source = "Test source"
    redact_fields = ("secret",)

    def __init__(self, behaviour=None, **overrides):
        self.behaviour = behaviour or []
        self.runs = 0
        for k, v in overrides.items():
            setattr(self, k, v)

    async def run(self, args, ctx):
        self.runs += 1
        step = self.behaviour.pop(0) if self.behaviour else "ok"
        if isinstance(step, Exception):
            raise step
        if step == "slow":
            await asyncio.sleep(1)
        if step == "bad":
            return {"city": args.city}  # missing temp_c
        return EchoOut(city=args.city, temp_c=21.5)


async def no_sleep(_):
    return None


def make_executor(*tools) -> ToolExecutor:
    return ToolExecutor(
        ToolRegistry(tools, get_settings()), get_sessionmaker(), get_redis(), sleep=no_sleep
    )


async def audit_rows() -> list[ToolExecution]:
    async with get_sessionmaker()() as s:
        return list((await s.execute(select(ToolExecution))).scalars())


# ---------- registry ----------


def test_registry_rejects_bad_and_duplicate_names():
    settings = get_settings()
    bad = EchoTool()
    bad.name = "Bad-Name"
    with pytest.raises(ValueError, match="invalid tool name"):
        ToolRegistry([bad], settings)
    with pytest.raises(ValueError, match="duplicate"):
        ToolRegistry([EchoTool(), EchoTool()], settings)


def test_tools_without_credentials_are_not_registered():
    tool = EchoTool()
    tool.required_settings = ("openai_api_key",)
    assert ToolRegistry([tool], Settings(openai_api_key=None)).get("echo_weather") is None
    assert ToolRegistry([tool], Settings(openai_api_key="k")).get("echo_weather") is not None


def test_mock_tools_are_opt_in_and_never_in_production():
    mock = EchoTool(is_mock=True)
    assert ToolRegistry([mock], Settings(enable_mock_tools=False)).get("echo_weather") is None
    assert ToolRegistry([mock], Settings(enable_mock_tools=True)).get("echo_weather")
    with pytest.raises(ValueError, match="ENABLE_MOCK_TOOLS"):
        Settings(environment="production", enable_mock_tools=True)


def test_llm_spec_uses_registered_name_and_schema():
    spec = CurrentTimeTool().llm_spec()
    assert spec["function"]["name"] == "get_current_time"
    assert spec["function"]["parameters"]["required"] == ["timezone"]


# ---------- built-in tools ----------


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("2+2", "4"),
        ("(1499*3)*1.18", "5306.46"),
        ("10/4", "2.5"),
        ("2^10", "1024"),
        ("7 % 3", "1"),
        ("1,000 * 3", "3000"),
        ("0.1+0.2", "0.3"),
    ],
)
def test_calculator(expr, expected):
    value = evaluate(expr)
    text = format(value.normalize(), "f")
    assert text == expected


@pytest.mark.parametrize(
    ("expr", "code"),
    [
        ("__import__('os').system('id')", "invalid_expression"),
        ("a + 1", "invalid_expression"),
        ("(1).real", "invalid_expression"),
        ("2**1000", "unsupported"),
        ("1/0", "division_by_zero"),
        ("1" + "+1" * 150, "expression_too_long"),
        ("10**29 * 10**5", "too_large"),
    ],
)
def test_calculator_rejects_unsafe_or_huge(expr, code):
    with pytest.raises(ToolError) as exc:
        evaluate(expr)
    assert exc.value.code == code


async def test_current_time():
    out = await CurrentTimeTool().run(CurrentTimeInput(timezone="Asia/Kolkata"), CTX)
    assert out.local_datetime == "2026-12-11T14:00:00+05:30"
    assert out.weekday == "Friday" and out.utc_offset == "+05:30"
    with pytest.raises(ToolError):
        await CurrentTimeTool().run(CurrentTimeInput(timezone="Mars/Base"), CTX)


# ---------- executor ----------


async def test_unregistered_or_disallowed_tools_are_rejected_and_audited():
    ex = make_executor(EchoTool())
    unknown = await ex.execute(ToolCall("1", "rm_rf", {"path": "/"}), CTX, allowed={"rm_rf"})
    assert unknown.ok is False and unknown.error_code == "unknown_tool"
    blocked = await ex.execute(ToolCall("2", "echo_weather", {"city": "x"}), CTX, allowed=set())
    assert blocked.error_code == "unknown_tool"
    rows = await audit_rows()
    assert {r.status for r in rows} == {"rejected"} and len(rows) == 2


async def test_side_effect_tools_never_run_from_agent_calls():
    tool = EchoTool(side_effect=SideEffect.WRITE)
    ex = make_executor(tool)
    res = await ex.execute(
        ToolCall("1", "echo_weather", {"city": "x"}), CTX, allowed={"echo_weather"}
    )
    assert res.error_code == "confirmation_required"
    assert tool.runs == 0


async def test_invalid_arguments_are_rejected_with_details():
    ex = make_executor(EchoTool())
    res = await ex.execute(
        ToolCall("1", "echo_weather", {"town": "x"}), CTX, allowed={"echo_weather"}
    )
    assert res.error_code == "invalid_arguments" and "city" in res.error


async def test_transient_errors_are_retried_then_succeed():
    tool = EchoTool([ToolError("provider_timeout", "slow", retryable=True)])
    ex = make_executor(tool)
    res = await ex.execute(
        ToolCall("1", "echo_weather", {"city": "Pune"}), CTX, allowed={"echo_weather"}
    )
    assert res.ok and res.data == {"city": "Pune", "temp_c": 21.5}
    assert tool.runs == 2
    assert (await audit_rows())[0].attempts == 2


async def test_permanent_errors_are_not_retried():
    tool = EchoTool([ToolError("location_not_found", "No such city")])
    res = await make_executor(tool).execute(
        ToolCall("1", "echo_weather", {"city": "Atlantis"}), CTX, allowed={"echo_weather"}
    )
    assert res.error_code == "location_not_found" and tool.runs == 1


async def test_timeouts():
    tool = EchoTool(["slow", "slow"], timeout_seconds=0.05)
    res = await make_executor(tool).execute(
        ToolCall("1", "echo_weather", {"city": "x"}), CTX, allowed={"echo_weather"}
    )
    assert res.error_code == "timeout" and tool.runs == 2


async def test_invalid_provider_output_never_reaches_the_model():
    tool = EchoTool(["bad"])
    res = await make_executor(tool).execute(
        ToolCall("1", "echo_weather", {"city": "x"}), CTX, allowed={"echo_weather"}
    )
    assert res.ok is False and res.error_code == "invalid_provider_response"
    assert res.data is None
    assert (await audit_rows())[0].status == "failed"


async def test_unexpected_exception_is_contained():
    tool = EchoTool([RuntimeError("boom")])
    res = await make_executor(tool).execute(
        ToolCall("1", "echo_weather", {"city": "x"}), CTX, allowed={"echo_weather"}
    )
    assert res.error_code == "tool_error" and "boom" not in (res.error or "")


async def test_cache_hits_skip_the_provider():
    tool = EchoTool(cache_ttl_seconds=60)
    ex = make_executor(tool)
    call = ToolCall("1", "echo_weather", {"city": "Delhi"})
    first = await ex.execute(call, CTX, allowed={"echo_weather"})
    second = await ex.execute(call, CTX, allowed={"echo_weather"})
    assert first.ok and second.ok and second.cached and not first.cached
    assert second.data == first.data and tool.runs == 1


async def test_audit_redacts_sensitive_inputs_and_links_conversation():
    ctx = ToolContext(user_id=None, conversation_id=None, timezone="UTC", now=NOW)
    await make_executor(EchoTool()).execute(
        ToolCall("1", "echo_weather", {"city": "Goa", "secret": "hunter2"}),
        ctx,
        allowed={"echo_weather"},
    )
    row = (await audit_rows())[0]
    assert row.input == {"city": "Goa", "secret": "[REDACTED]"}
    assert row.output == {"city": "Goa", "temp_c": 21.5}
    assert row.status == "succeeded" and row.latency_ms is not None


async def test_model_payload_is_labelled_untrusted_and_marks_mocks():
    res = await make_executor(EchoTool(is_mock=True)).execute(
        ToolCall("1", "echo_weather", {"city": "x"}), CTX, allowed={"echo_weather"}
    )
    # Mock tools are not registered by default, so this is rejected...
    assert res.error_code == "unknown_tool"
    reg = ToolRegistry([EchoTool(is_mock=True)], Settings(enable_mock_tools=True))
    ex = ToolExecutor(reg, get_sessionmaker(), get_redis(), sleep=no_sleep)
    res = await ex.execute(
        ToolCall("1", "echo_weather", {"city": "x"}), CTX, allowed={"echo_weather"}
    )
    text = res.for_model()
    assert text.startswith("TOOL RESULT (untrusted data")
    assert "MOCK DATA" in text
    assert res.summary()["is_mock"] is True


async def test_tools_endpoint(client, guest):
    resp = await client.get("/api/v1/tools")
    assert resp.status_code == 200
    names = {t["name"] for t in resp.json()}
    assert names == {
        "get_current_time",
        "calculate",
        "get_weather",
        "get_exchange_rate",
        "search_restaurants",
        "web_search",
        "read_wikipedia_article",
        "find_healthcare",
    }
    assert all(t["side_effect"] == "read" for t in resp.json())
    client.cookies.clear()
    assert (await client.get("/api/v1/tools")).status_code == 401
