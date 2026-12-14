"""Phase 6: the agent can only propose side effects; only the user's confirmation runs them."""

import asyncio
import uuid
from datetime import timedelta
from typing import ClassVar

import pytest
from pydantic import BaseModel
from sqlalchemy import select, update

from app.core.clock import utcnow
from app.core.config import Settings
from app.db.models import ActionProposal, ToolExecution
from app.db.redis import get_redis
from app.db.session import get_sessionmaker
from app.llm.types import ToolCall
from app.orchestrator.graph import Triage
from app.tools.base import ActionSummary, SideEffect, Tool, ToolContext, ToolError
from app.tools.catalog import all_tools
from app.tools.registry import ToolRegistry
from tests.conftest import new_conversation, send

RESTAURANT = Triage(
    domain="restaurant_booking",
    intent="book_table",
    needs_realtime_data=False,
    is_action_request=True,
    confidence=0.9,
)
BOOKING = {
    "restaurant_name": "Pal Dhaba",
    "city": "Chandigarh",
    "date": "2026-12-20",
    "time": "20:00",
    "party_size": 2,
    "guest_name": "Asha",
}


class PayIn(BaseModel):
    amount_inr: int


class PayOut(BaseModel):
    paid: bool


class FlakyWrite(Tool[PayIn, PayOut]):
    """WRITE/FINANCIAL test double whose behaviour each test sets."""

    name = "flaky_write"
    description = "test"
    domain = "restaurant_booking"
    input_model = PayIn
    output_model = PayOut
    activity_label = "Doing a test write"
    source = "Test"
    side_effect = SideEffect.WRITE
    behaviour: object = "ok"
    runs = 0
    keys: ClassVar[list[str | None]] = []

    async def run(self, args, ctx):
        type(self).runs += 1
        type(self).keys.append(ctx.idempotency_key)
        if isinstance(self.behaviour, Exception):
            raise self.behaviour
        if self.behaviour == "slow":
            await asyncio.sleep(1)
        return PayOut(paid=True)


class Payment(FlakyWrite):
    name = "pay_deposit"
    side_effect = SideEffect.FINANCIAL

    def describe(self, args):
        return ActionSummary(title="Pay deposit", total=f"INR {args.amount_inr:,}.00")


@pytest.fixture(autouse=True)
def reset_doubles():
    FlakyWrite.behaviour, FlakyWrite.runs, FlakyWrite.keys = "ok", 0, []
    Payment.behaviour = "ok"


@pytest.fixture
def registry() -> ToolRegistry:
    # Overrides conftest: mock booking tool on, plus test doubles.
    return ToolRegistry([*all_tools(), FlakyWrite(), Payment()], Settings(enable_mock_tools=True))


@pytest.fixture
def orchestrator(app):
    return app.state.orchestrator


async def me(client) -> uuid.UUID:
    return uuid.UUID((await client.get("/api/v1/me")).json()["id"])


async def propose(client, orchestrator, name, args, cid=None):
    """Create a proposal the way the agent loop does (bypassing the LLM)."""
    cid = cid or await new_conversation(client)
    ctx = ToolContext(await me(client), uuid.UUID(cid), "Asia/Kolkata", utcnow())
    result, block = await orchestrator.proposals.propose(
        ToolCall("c", name, args), ctx, allowed={name}
    )
    return cid, result, block


async def proposals() -> list[ActionProposal]:
    async with get_sessionmaker()() as s:
        return list((await s.execute(select(ActionProposal))).scalars())


async def executions() -> list[ToolExecution]:
    async with get_sessionmaker()() as s:
        return list((await s.execute(select(ToolExecution))).scalars())


async def confirm(client, block, **body):
    return await client.post(
        f"/api/v1/actions/{block['proposal_id']}/confirm",
        json={"args_hash": block["args_hash"], **body},
    )


# ---------- the agent proposes, never executes ----------


async def test_booking_workflow_proposes_from_validated_details(client, guest, fake):
    from app.orchestrator.booking import BookingExtraction

    fake.triage = RESTAURANT
    fake.extraction = BookingExtraction(intent="book", ready_to_book=True, **BOOKING)
    fake.reply = "Please confirm below."
    cid = await new_conversation(client)
    _, events = await send(client, cid, "Book Pal Dhaba for 2 on the 20th at 8pm, name Asha")

    # The booking tool is never offered to the model; the workflow proposed it.
    assert "book_restaurant_table" not in fake.chat_calls()[0].tool_names
    card = next(d["block"] for e, d in events if e == "block")
    assert card["type"] == "action_proposal" and card["status"] == "pending"
    assert card["summary"]["title"] == "Book a table at Pal Dhaba" and card["is_mock"] is True
    assert {"label": "Guests", "value": "2"} in card["summary"]["details"]
    system = fake.chat_calls()[0].messages[0].content
    assert "confirmation card with exactly these details is now shown" in system

    assert await executions() == []  # nothing ran
    [p] = await proposals()
    assert p.status == "pending" and p.args["party_size"] == 2
    stored = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()[1]
    assert p.message_id == uuid.UUID(stored["id"])
    assert stored["blocks"][0]["proposal_id"] == str(p.id)


async def test_without_a_booking_provider_the_user_is_helped_to_book_directly(
    client, guest, fake, app
):
    from app.orchestrator.booking import BookingExtraction
    from app.orchestrator.graph import Orchestrator

    app.state.orchestrator = Orchestrator(
        app.state.orchestrator.gateway,
        None,
        ToolRegistry(all_tools(), Settings()),
        app.state.orchestrator.executor,
    )
    fake.triage = RESTAURANT
    fake.extraction = BookingExtraction(intent="book", ready_to_book=True, **BOOKING)
    cid = await new_conversation(client)
    _, events = await send(client, cid, "book it")
    assert "search_restaurants" in fake.chat_calls()[0].tool_names
    assert "not connected for real restaurants" in fake.chat_calls()[0].messages[0].content
    assert not [e for e, _ in events if e == "block"] and await proposals() == []


async def test_invalid_arguments_create_no_proposal(client, guest, orchestrator):
    _, result, block = await propose(
        client, orchestrator, "book_restaurant_table", {"restaurant_name": "X"}
    )
    assert block is None and result.error_code == "invalid_arguments"
    assert "Ask the user" in result.error and await proposals() == []


async def test_only_one_proposal_per_reply(client, guest, fake, monkeypatch):
    # A domain that lets the model call an action tool directly (generic agent loop).
    from dataclasses import replace

    from app.orchestrator.domains import DOMAINS_BY_NAME

    general = DOMAINS_BY_NAME["general"]
    monkeypatch.setitem(
        DOMAINS_BY_NAME, "general", replace(general, tools=(*general.tools, "flaky_write"))
    )
    fake.script = [
        [
            ToolCall("a", "flaky_write", {"amount_inr": 1}),
            ToolCall("b", "flaky_write", {"amount_inr": 2}),
        ],
        "Confirm?",
    ]
    cid = await new_conversation(client)
    _, events = await send(client, cid, "do two things")
    results = [d for e, d in events if e == "tool_result"]
    assert [r["ok"] for r in results] == [True, False]
    assert results[1]["error_code"] == "one_action_at_a_time"
    assert len(await proposals()) == 1 and FlakyWrite.runs == 0


async def test_newer_proposal_replaces_older_pending_one(client, guest, orchestrator):
    cid, _, first = await propose(client, orchestrator, "book_restaurant_table", BOOKING)
    _, _, second = await propose(
        client, orchestrator, "book_restaurant_table", {**BOOKING, "time": "21:00"}, cid
    )
    by_id = {str(p.id): p for p in await proposals()}
    assert by_id[first["proposal_id"]].status == "cancelled"
    assert by_id[second["proposal_id"]].status == "pending"
    resp = await confirm(client, first)
    assert resp.status_code == 409 and resp.json()["code"] == "action_not_pending"


# ---------- confirmation ----------


async def test_confirm_runs_stored_args_once_and_reports_outcome(client, guest, orchestrator):
    cid, _, block = await propose(client, orchestrator, "book_restaurant_table", BOOKING)
    resp = await confirm(client, block)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "succeeded" and "is booked" in body["outcome_message"]

    [row] = await executions()
    assert row.status == "succeeded" and row.idempotency_key == block["proposal_id"]
    assert row.input["guest_name"] == "[REDACTED]" and row.output["confirmation_code"].startswith(
        "MOCK-"
    )
    messages = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()
    outcome = messages[-1]
    assert outcome["blocks"][0]["type"] == "action_result"
    assert outcome["blocks"][0]["reference"] == row.output["confirmation_code"]
    assert "Mock integration" in outcome["content"]

    again = await confirm(client, block)
    assert again.status_code == 409 and again.json()["code"] == "action_not_pending"
    assert len(await executions()) == 1


async def test_concurrent_confirms_execute_once(client, guest, orchestrator):
    _, _, block = await propose(client, orchestrator, "flaky_write", {"amount_inr": 5})
    FlakyWrite.behaviour = "slow-ish"
    responses = await asyncio.gather(*(confirm(client, block) for _ in range(3)))
    assert sorted(r.status_code for r in responses) == [200, 409, 409]
    assert FlakyWrite.runs == 1


async def test_stale_hash_and_other_users_are_refused(client, guest, orchestrator, app):
    _, _, block = await propose(client, orchestrator, "book_restaurant_table", BOOKING)
    resp = await client.post(
        f"/api/v1/actions/{block['proposal_id']}/confirm", json={"args_hash": "0" * 64}
    )
    assert resp.status_code == 409 and resp.json()["code"] == "action_changed"

    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as other:
        await other.post("/api/v1/session", json={})
        assert (await confirm(other, block)).status_code == 404
        cancel = await other.post(f"/api/v1/actions/{block['proposal_id']}/cancel")
        assert cancel.status_code == 404
    assert (await proposals())[0].status == "pending"


async def test_expired_proposals_cannot_be_confirmed(client, guest, orchestrator):
    _, _, block = await propose(client, orchestrator, "book_restaurant_table", BOOKING)
    async with get_sessionmaker()() as s:
        await s.execute(update(ActionProposal).values(expires_at=utcnow() - timedelta(seconds=1)))
        await s.commit()
    resp = await confirm(client, block)
    assert resp.status_code == 409 and resp.json()["code"] == "action_expired"
    assert (await proposals())[0].status == "expired"
    assert await executions() == []


async def test_cancel(client, guest, orchestrator):
    cid, _, block = await propose(client, orchestrator, "book_restaurant_table", BOOKING)
    resp = await client.post(f"/api/v1/actions/{block['proposal_id']}/cancel")
    assert resp.status_code == 200 and resp.json()["status"] == "cancelled"
    assert (await confirm(client, block)).status_code == 409
    messages = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()
    assert "Nothing was done" in messages[-1]["content"]
    assert await executions() == []


async def test_confirm_waits_for_a_streaming_reply(client, guest, orchestrator):
    cid, _, block = await propose(client, orchestrator, "book_restaurant_table", BOOKING)
    await get_redis().set(f"lock:conversation:{cid}", "busy")
    resp = await confirm(client, block)
    assert resp.status_code == 409 and resp.json()["code"] == "conflict"
    assert (await proposals())[0].status == "pending"


async def test_tampered_stored_args_never_run(client, guest, orchestrator):
    _, _, block = await propose(client, orchestrator, "flaky_write", {"amount_inr": 5})
    async with get_sessionmaker()() as s:
        await s.execute(update(ActionProposal).values(args={"amount_inr": 5000}))
        await s.commit()
    body = (await confirm(client, block)).json()
    assert body["status"] == "failed" and body["error_code"] == "integrity_error"
    assert FlakyWrite.runs == 0


# ---------- outcomes ----------


@pytest.mark.parametrize(
    ("behaviour", "status", "code"),
    [
        (ToolError("slot_taken", "That slot is no longer available."), "failed", "slot_taken"),
        (
            ToolError("provider_timeout", "timed out", retryable=True),
            "pending_verification",
            "provider_timeout",
        ),
        (RuntimeError("boom"), "pending_verification", "tool_error"),
    ],
)
async def test_outcomes_are_never_retried(client, guest, orchestrator, behaviour, status, code):
    FlakyWrite.behaviour = behaviour
    cid, _, block = await propose(client, orchestrator, "flaky_write", {"amount_inr": 5})
    body = (await confirm(client, block)).json()
    assert body["status"] == status and body["error_code"] == code
    assert FlakyWrite.runs == 1 and FlakyWrite.keys == [block["proposal_id"]]
    [row] = await executions()
    assert row.status == ("failed" if status == "failed" else "unknown")
    last = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()[-1]["content"]
    assert ("Nothing was done" in last) if status == "failed" else ("don't try again" in last)


async def test_timeouts_are_pending_verification(client, guest, orchestrator, monkeypatch):
    monkeypatch.setattr(FlakyWrite, "timeout_seconds", 0.05)
    FlakyWrite.behaviour = "slow"
    _, _, block = await propose(client, orchestrator, "flaky_write", {"amount_inr": 5})
    body = (await confirm(client, block)).json()
    assert body["status"] == "pending_verification" and body["error_code"] == "timeout"


async def test_financial_actions_need_the_exact_total(client, guest, orchestrator):
    _, _, block = await propose(client, orchestrator, "pay_deposit", {"amount_inr": 2400})
    assert block["summary"]["total"] == "INR 2,400.00"
    resp = await confirm(client, block)
    assert resp.status_code == 422 and resp.json()["code"] == "amount_mismatch"
    resp = await confirm(client, block, confirm_total="INR 2,400")
    assert resp.status_code == 422
    resp = await confirm(client, block, confirm_total="INR 2,400.00")
    assert resp.status_code == 200 and resp.json()["status"] == "succeeded"


async def test_read_executor_still_refuses_side_effects(executor_for_registry=None):
    from app.tools.executor import ToolExecutor

    reg = ToolRegistry([FlakyWrite()], Settings())
    ex = ToolExecutor(reg, get_sessionmaker(), get_redis())
    ctx = ToolContext(None, None, "UTC", utcnow())
    res = await ex.execute(
        ToolCall("1", "flaky_write", {"amount_inr": 1}), ctx, allowed={"flaky_write"}
    )
    assert res.error_code == "confirmation_required" and FlakyWrite.runs == 0
