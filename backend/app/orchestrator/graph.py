"""Root LangGraph workflow for one conversation turn.

    START -> triage -> (general_answer | restaurant_booking | capability_gap) -> END

`restaurant_booking` is a deterministic workflow (see booking.py): extract details ->
merge into the checkpointed draft -> validate in code -> propose when complete and the
user asks -> the LLM writes the reply (with READ tools such as restaurant search).

`general_answer` is a bounded tool-calling loop: the model may request the domain's
registered READ tools, the executor validates and runs them, results go back to the model
as labelled untrusted data, and after at most N rounds the model must answer.

- Turn inputs (history, user context) travel in the *runtime context*, which is NOT
  checkpointed: the `messages` table stays the single source of chat history.
- The graph *state* holds only durable working data (turn count, last triage). It is
  checkpointed in PostgreSQL per conversation (thread_id = conversation id) and will hold
  task state (collected booking details, pending confirmations) from Phase 6.
- Nodes stream progress and text to the caller through LangGraph's custom stream writer.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Literal, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from opentelemetry.trace import Span
from pydantic import BaseModel, Field

from app.actions.proposals import ProposalStore
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.tracing import traced_stream
from app.llm.gateway import LLMGateway
from app.llm.types import (
    ChatMessage,
    Completed,
    TextDelta,
    ToolCall,
    ToolCallsRequested,
    Usage,
)
from app.orchestrator import booking
from app.orchestrator.domains import DOMAINS_BY_NAME, DomainSpec, get_domain
from app.orchestrator.prompts import answer_system_prompt, booking_prompt, triage_system_prompt
from app.tools.base import SideEffect, ToolContext
from app.tools.executor import ToolExecutor, ToolResult
from app.tools.registry import ToolRegistry

log = get_logger(__name__)


# ---------- Triage (structured LLM output) ----------


class Entity(BaseModel):
    name: str = Field(description="snake_case name, e.g. location, date, party_size")
    value: str


class Triage(BaseModel):
    domain: str = Field(description="One of the listed domain names")
    intent: str = Field(description="Short snake_case intent, e.g. get_weather, book_table")
    needs_realtime_data: bool
    is_action_request: bool
    entities: list[Entity] = Field(default_factory=list)
    missing_details: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)


FALLBACK_TRIAGE = Triage(
    domain="general",
    intent="unknown",
    needs_realtime_data=False,
    is_action_request=False,
    confidence=0,
)


# ---------- State and per-turn context ----------


class TurnState(TypedDict, total=False):
    turn_count: int
    triage: dict[str, Any]
    # Restaurant booking details collected across turns (BookingDraft).
    booking: dict[str, Any]


@dataclass(frozen=True)
class TurnContext:
    """Per-turn inputs. Not persisted in checkpoints."""

    history: list[ChatMessage]  # previous messages, oldest first
    user_message: str
    timezone: str
    user_name: str | None
    now: datetime
    user_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None


@dataclass
class TurnResult:
    reply: str = ""
    triage: Triage = field(default_factory=FALLBACK_TRIAGE.model_copy)
    provider: str | None = None
    model: str | None = None
    usage: Usage = field(default_factory=Usage)
    latency_ms: int = 0
    # Safe summaries of tool calls made this turn (no raw data).
    tools: list[dict[str, Any]] = field(default_factory=list)
    # Typed data cards (weather, exchange_rate, news) built from successful tool results.
    blocks: list[dict[str, Any]] = field(default_factory=list)


def _same_data(block: dict[str, Any], existing: list[dict[str, Any]]) -> bool:
    def strip(b: dict[str, Any]) -> dict[str, Any]:
        # "kind" only describes how a place search was asked; the same places = same card.
        return {k: v for k, v in b.items() if k not in ("retrieved_at", "cached", "kind")}

    return any(strip(block) == strip(b) for b in existing)


# ---------- Graph ----------


class Orchestrator:
    def __init__(
        self,
        gateway: LLMGateway,
        checkpointer: BaseCheckpointSaver[Any] | None,
        registry: ToolRegistry,
        executor: ToolExecutor,
        *,
        allow_actions: bool = True,
    ):
        self.gateway = gateway
        self.registry = registry
        self.executor = executor
        self.proposals = ProposalStore(executor)
        # Stateless chats (no database) never offer side-effecting tools.
        self.allow_actions = allow_actions
        self.graph = self._build(checkpointer)

    def _effective(self, name: str) -> DomainSpec:
        """A domain is available when declared so or once any of its tools is registered
        (e.g. the dev-only mock booking tool makes restaurant_booking usable)."""
        domain = get_domain(name)
        own = [t for t in self._tools_for(domain.tools) if t.domain == domain.name]
        if not domain.available and own:
            return replace(domain, available=True)
        return domain

    def _build(
        self, checkpointer: BaseCheckpointSaver[Any] | None
    ) -> CompiledStateGraph[Any, Any, Any, Any]:
        g = StateGraph(TurnState, context_schema=TurnContext)
        g.add_node("triage", self._triage)
        g.add_node("general_answer", self._answer)
        g.add_node("restaurant_booking", self._restaurant_booking)
        g.add_node("capability_gap", self._answer)
        g.add_edge(START, "triage")
        g.add_conditional_edges(
            "triage", self._route, ["general_answer", "restaurant_booking", "capability_gap"]
        )
        for node in ("general_answer", "restaurant_booking", "capability_gap"):
            g.add_edge(node, END)
        return g.compile(checkpointer=checkpointer)

    def _route(
        self, state: TurnState
    ) -> Literal["general_answer", "restaurant_booking", "capability_gap"]:
        domain = self._effective(state.get("triage", {}).get("domain", "general"))
        if not domain.available:
            return "capability_gap"
        return "restaurant_booking" if domain.name == "restaurant_booking" else "general_answer"

    async def _triage(self, state: TurnState, runtime: Runtime[TurnContext]) -> TurnState:
        ctx = runtime.context
        write = get_stream_writer()
        write({"type": "status", "stage": "understanding"})
        messages = [
            ChatMessage("system", triage_system_prompt(ctx.now, ctx.timezone)),
            *ctx.history[-8:],
            ChatMessage("user", ctx.user_message),
        ]
        try:
            triage, usage, provider = await self.gateway.structured("fast", messages, Triage)
            if triage.domain not in DOMAINS_BY_NAME:
                triage = triage.model_copy(update={"domain": "general"})
        except Exception as exc:
            # Triage is an optimisation: if it fails, answer as a general question.
            log.warning("triage_failed", error=type(exc).__name__)
            triage, usage, provider = FALLBACK_TRIAGE, Usage(), None
        write(
            {"type": "_triage", "triage": triage.model_dump(), "usage": usage, "provider": provider}
        )
        write({"type": "status", "stage": "answering", "domain": triage.domain})
        return {"turn_count": state.get("turn_count", 0) + 1, "triage": triage.model_dump()}

    async def _answer(self, state: TurnState, runtime: Runtime[TurnContext]) -> TurnState:
        domain = self._effective(state.get("triage", {}).get("domain", "general"))
        await self._respond(runtime.context, domain, get_stream_writer())
        return {}

    async def _restaurant_booking(
        self, state: TurnState, runtime: Runtime[TurnContext]
    ) -> TurnState:
        ctx = runtime.context
        write = get_stream_writer()
        domain = self._effective("restaurant_booking")
        draft = booking.BookingDraft.model_validate(state.get("booking") or {})
        extraction: booking.BookingExtraction | None = None
        try:
            extraction, usage, _ = await self.gateway.structured(
                "fast",
                [
                    ChatMessage("system", booking.extraction_prompt(ctx.now, ctx.timezone, draft)),
                    *ctx.history[-10:],
                    ChatMessage("user", ctx.user_message),
                ],
                booking.BookingExtraction,
            )
            write({"type": "_usage", "usage": usage})
            draft = booking.merge(draft, extraction)
        except Exception as exc:
            log.warning("booking_extraction_failed", error=type(exc).__name__)
        missing, problems = booking.validate(draft, ctx.now, ctx.timezone)

        book_tool = self.registry.get("book_restaurant_table") if self.allow_actions else None
        outcome = "not_requested"
        if extraction and extraction.ready_to_book:
            if book_tool is None:
                outcome = "no_booking_provider"
            elif missing or problems:
                outcome = "incomplete"
            elif ctx.user_id is None or ctx.conversation_id is None:
                outcome = "no_booking_provider"
            else:
                write(
                    {
                        "type": "status",
                        "stage": "using_tool",
                        "tool": book_tool.name,
                        "label": book_tool.activity_label,
                    }
                )
                call = ToolCall(
                    f"booking-{uuid.uuid4().hex[:8]}", book_tool.name, booking.tool_args(draft)
                )
                tool_ctx = ToolContext(ctx.user_id, ctx.conversation_id, ctx.timezone, ctx.now)
                res, block = await self.proposals.propose(call, tool_ctx, allowed={book_tool.name})
                write({"type": "tool_result", **res.summary()})
                if block:
                    write({"type": "block", "block": block})
                    outcome = "proposed"
                else:
                    outcome = "proposal_failed"
                    problems.append(res.error or "the booking could not be prepared")

        note = booking_prompt(
            draft=booking.describe(draft),
            missing=missing,
            problems=problems,
            outcome=outcome,
            booking_is_mock=bool(book_tool and book_tool.is_mock),
            browsing=bool(extraction and extraction.intent in ("browse", "other")),
        )
        write({"type": "status", "stage": "answering", "domain": domain.name})
        await self._respond(ctx, domain, write, extra_system=note, offer_actions=False)
        return {"booking": draft.model_dump()}

    async def _respond(
        self,
        ctx: TurnContext,
        domain: DomainSpec,
        write: Any,
        *,
        extra_system: str | None = None,
        offer_actions: bool = True,
    ) -> None:
        """Bounded tool-calling loop that writes the reply."""
        system = answer_system_prompt(
            now=ctx.now, timezone=ctx.timezone, user_name=ctx.user_name, domain=domain
        )
        if extra_system:
            system += "\n\n" + extra_system
        messages = [
            ChatMessage("system", system),
            *ctx.history,
            ChatMessage("user", ctx.user_message),
        ]
        # Tools of an available domain. READ tools run directly; WRITE/FINANCIAL tools
        # only ever create a proposal the user must confirm.
        # Unavailable domains may research (read-only tools) but never act.
        tools = [
            t
            for t in self._tools_for(domain.tools)
            if t.side_effect is SideEffect.READ or (offer_actions and domain.available)
        ]
        specs = [t.llm_spec() for t in tools] or None
        allowed = {t.name for t in tools}
        tool_ctx = ToolContext(ctx.user_id, ctx.conversation_id, ctx.timezone, ctx.now)
        settings = get_settings()
        max_rounds = settings.agent_max_tool_rounds
        proposals_made = 0

        for round_no in range(max_rounds + 1):
            # The final round offers no tools, which forces a written answer.
            offered = specs if round_no < max_rounds else None
            requested: ToolCallsRequested | None = None
            async for event in self.gateway.stream("chat", messages, offered):
                if isinstance(event, Completed):
                    write({"type": "_completed", "completed": event})
                elif isinstance(event, ToolCallsRequested):
                    requested = event
                elif isinstance(event, TextDelta):
                    write({"type": "delta", "text": event.text})
            if requested is None:
                break

            calls = requested.calls[: settings.agent_max_tool_calls_per_round]
            for call in calls:
                tool = self.registry.get(call.name)
                write(
                    {
                        "type": "status",
                        "stage": "using_tool",
                        "tool": call.name,
                        "label": tool.activity_label if tool and call.name in allowed else None,
                    }
                )
            reads = [c for c in calls if not self._is_action(c.name)]
            read_results = iter(await self.executor.execute_many(reads, tool_ctx, allowed=allowed))
            results: list[ToolResult] = []
            for call in calls:
                if not self._is_action(call.name):
                    res = next(read_results)
                    block = self._ui_block(res)
                elif proposals_made >= 1:
                    res = ToolResult(
                        call.id,
                        call.name,
                        ok=False,
                        error_code="one_action_at_a_time",
                        error="Only one action can be proposed per reply. Propose the others "
                        "after the user decides on this one.",
                    )
                    block = None
                else:
                    res, block = await self.proposals.propose(call, tool_ctx, allowed=allowed)
                    proposals_made += 1 if block else 0
                results.append(res)
                write({"type": "tool_result", **res.summary()})
                if block:
                    write({"type": "block", "block": block})
            if requested.text:
                write({"type": "delta", "text": "\n\n"})
            messages.append(ChatMessage("assistant", requested.text, tool_calls=tuple(calls)))
            messages.extend(
                ChatMessage("tool", res.for_model(), tool_call_id=call.id)
                for call, res in zip(calls, results, strict=True)
            )
            write({"type": "status", "stage": "answering", "domain": domain.name})

    def _tools_for(self, names: tuple[str, ...]) -> list[Any]:
        tools = self.registry.for_names(names)
        if self.allow_actions:
            return tools
        return [t for t in tools if t.side_effect is SideEffect.READ]

    def _is_action(self, name: str) -> bool:
        tool = self.registry.get(name)
        return tool is not None and tool.side_effect is not SideEffect.READ

    def _ui_block(self, res: ToolResult) -> dict[str, Any] | None:
        tool = self.registry.get(res.tool)
        if not (res.ok and tool and res.data):
            return None
        try:
            block = tool.ui_block(res.data)
        except Exception:
            log.exception("ui_block_failed", tool=res.tool)
            return None
        if not block:
            return None
        return {
            **block,
            "source": res.source,
            "retrieved_at": res.fetched_at.isoformat() if res.fetched_at else None,
            "is_mock": res.is_mock,
        }

    def run(
        self, conversation_id: uuid.UUID, ctx: TurnContext, result: TurnResult
    ) -> AsyncIterator[dict[str, Any]]:
        """Run one turn. Yields public events (status, delta) and fills `result`."""

        def note(s: Span, event: dict[str, Any]) -> None:
            if event.get("type") == "status" and event.get("domain"):
                s.set_attribute("turn.domain", event["domain"])
            elif event.get("type") == "tool_result":
                s.set_attribute("turn.tool_calls", len(result.tools))

        return traced_stream(
            "chat.turn",
            self._run(conversation_id, ctx, result),
            note,
            current=True,
            attributes={
                "turn.stateless": ctx.conversation_id is None,
                "turn.actions_allowed": self.allow_actions,
            },
        )

    async def _run(
        self, conversation_id: uuid.UUID, ctx: TurnContext, result: TurnResult
    ) -> AsyncIterator[dict[str, Any]]:
        config: RunnableConfig = {"configurable": {"thread_id": str(conversation_id)}}
        parts: list[str] = []
        async for event in self.graph.astream({}, config, context=ctx, stream_mode="custom"):
            kind = event.get("type")
            if kind == "_triage":
                result.triage = Triage.model_validate(event["triage"])
                result.usage.add(event["usage"])
            elif kind == "_usage":
                result.usage.add(event["usage"])
            elif kind == "_completed":
                done: Completed = event["completed"]
                result.provider, result.model = done.provider, done.model
                result.usage.add(done.usage)
                result.latency_ms += done.latency_ms
            else:
                if kind == "tool_result":
                    result.tools.append({k: v for k, v in event.items() if k != "type"})
                if kind == "block":
                    if _same_data(event["block"], result.blocks):
                        continue  # the model fetched the same data twice
                    result.blocks.append(event["block"])
                if kind == "delta":
                    parts.append(event["text"])
                    result.reply = "".join(parts)
                yield event
        result.reply = "".join(parts)
