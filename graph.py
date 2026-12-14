"""LangGraph workflow for the central booking agent.

    START -> intent_detection -> environment_context -> domain_routing
                                                          |
        +---------------------+---------------------------+----------------------+
        v                     v                                                  v
   clinic_booking      florist_ordering   (one planner node per domain)   response_generation
        |  ^                  |  ^                                     (clarify / out-of-scope / help)
        |  +---- tool_execution <-+
        v                |
  information_collection |  (error)            validation --(error)--> error_handling
        |                +--------> error_handling --retry--> tool_execution / validation
        v                                          \--replan--> planner      \--respond--> response_generation
  response_generation -> END
"""
from __future__ import annotations

import logging
import time
from typing import Any

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

import config
from config import Environment, Settings
from intent import IntentDetector
from playbook import resolve_args, safe_format
from prompts import GENERIC_MESSAGES
from state import (
    AWAITING_CONFIRMATION, COLLECTING, COMPLETED, FAILED, IDLE, START_INTENTS,
    AgentState, IntentResult,
)
from tools import run_tool
from tools.base import (
    CONFLICT, INVALID_INPUT, NOT_FOUND, TRANSIENT, UNAVAILABLE, VALIDATION_FAILED,
)
from workflows import WORKFLOWS, BaseWorkflow, Work

log = logging.getLogger("graph")

MAX_REPLANS = 3
RESPOND = "response_generation"


def _last_human_text(messages: list[AnyMessage]) -> str:
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            return str(m.content)
    return ""


def _last_ai_text(messages: list[AnyMessage]) -> str:
    for m in reversed(messages):
        if isinstance(m, AIMessage):
            return str(m.content)
    return ""


def _full_reset() -> dict:
    return {"slots": {}, "results": {}, "pending_action": None, "confirmed": False, "stage": IDLE,
            "booking_status": "none", "booking": None, "awaiting": []}


def build_graph(detector: IntentDetector, settings: Settings, checkpointer: BaseCheckpointSaver | None = None):
    node_of = {d: wf.node_name for d, wf in WORKFLOWS.items()}

    # ------------------------------------------------------------ 1. intent
    def intent_detection(state: AgentState) -> dict:
        text = _last_human_text(state["messages"])
        pending = state.get("pending_action")
        context = {
            "today": config.today().isoformat(),
            "weekday": config.today().strftime("%A"),
            "environment": Environment.parse(state.get("environment")).value,
            "domain": state.get("domain") or "unknown",
            "stage": state.get("stage") or IDLE,
            "awaiting": state.get("awaiting") or [],
            "pending_confirmation": pending["summary"] if pending else None,
            "already_collected": state.get("slots") or {},
            "last_agent_message": _last_ai_text(state["messages"][:-1]),
        }
        try:
            result = detector.detect(text, context)
        except Exception:  # noqa: BLE001 - never crash the conversation on NLU failure
            log.exception("intent detection failed")
            result = IntentResult(intent="unknown", domain="unknown")
        log.info("intent=%s domain=%s confirmation=%s", result.intent, result.domain, result.confirmation)
        return {
            "intent": result.model_dump(), "turn_applied": False, "route": "", "next_action": None,
            "current_step": None, "current_call": None, "error": None, "error_route": "",
            "retry_count": 0, "replans": 0, "response_kind": None, "response_data": {}, "response": "",
        }

    # -------------------------------------------------- 2. environment context
    def environment_context(state: AgentState) -> dict:
        env = Environment.parse(state.get("environment")).value
        intent_domain = (state.get("intent") or {}).get("domain", "unknown")
        prior = state.get("domain") or "unknown"
        update: dict[str, Any] = {"environment": env}
        if env != "unknown":                      # explicit runtime context always wins
            domain = env
            if prior not in ("unknown", env):
                log.info("environment changed %s -> %s: resetting conversation state", prior, env)
                update.update(_full_reset())
        else:                                     # host did not say: infer, but remember
            domain = intent_domain if intent_domain != "unknown" else prior
            if prior not in ("unknown", domain):
                log.info("domain switched %s -> %s: resetting workflow", prior, domain)
                update.update(_full_reset())
        update["domain"] = domain
        # load the logged-in user's profile from application context (never ask for what we know)
        wf = WORKFLOWS.get(domain)
        results = dict(update.get("results", state.get("results") or {}))
        if wf and state.get("user_id") and wf.identity_key not in results:
            res = run_tool(domain, wf.profile_tool, {wf.profile_arg: state["user_id"]})
            if res["ok"]:
                results[wf.identity_key] = {**res["data"][wf.identity_key], "_source": "context"}
                update["results"] = results
            else:
                log.warning("could not load app-context user %s: %s", state["user_id"], res["error"]["message"])
        return update

    # ------------------------------------------------------- 3. domain routing
    def domain_routing(state: AgentState) -> dict:
        domain, env = state.get("domain", "unknown"), state.get("environment", "unknown")
        it = state["intent"]
        intent = it["intent"]
        wf = WORKFLOWS.get(domain)
        if wf is None:  # runtime environment unknown and the message did not reveal the domain
            if intent in ("smalltalk",):
                return {"route": RESPOND, "response_kind": "help_generic", "response_data": {}}
            return {"route": RESPOND, "response_kind": "clarify_domain", "response_data": {}}
        if env != "unknown" and it["domain"] not in ("unknown", domain):
            return {"route": RESPOND, "response_kind": "out_of_scope",
                    "response_data": {"environment_label": domain}}
        stage = state.get("stage") or IDLE
        active = stage in (COLLECTING, AWAITING_CONFIRMATION)
        if (intent in ("smalltalk", "unknown") and not wf.has_entities(it) and not active
                and it.get("confirmation", "none") == "none"):
            return {"route": RESPOND, "response_kind": "help", "response_data": {}}
        return {"route": wf.node_name}

    # --------------------------------------- 4/5. domain planner nodes (clinic / florist)
    def make_workflow_node(wf: BaseWorkflow):
        def node(state: AgentState) -> dict:
            w = Work.from_state(state)
            if not state.get("turn_applied"):
                wf.apply_turn(w)
            wf.plan(w)
            log.info("[%s] next_action=%s step=%s stage=%s", wf.domain, w.next_action, w.current_step, w.stage)
            return {**w.to_update(), "turn_applied": True}

        node.__name__ = wf.node_name
        return node

    # ----------------------------------------------- 6. information collection
    def information_collection(state: AgentState) -> dict:
        wf = WORKFLOWS[state["domain"]]
        data = dict(state.get("response_data") or {})
        data["question"] = wf.ask_text(data.get("slots", []))
        return {"response_kind": "ask", "response_data": data}

    # -------------------------------------------------------- 7. tool execution
    def tool_execution(state: AgentState) -> dict:
        domain, call = state["domain"], dict(state["current_call"])
        wf = WORKFLOWS[domain]
        w = Work.from_state(state)
        step = wf.playbook.step(call["step"])
        result = run_tool(domain, call["tool"], call["args"])
        if not result["ok"] and result["error"]["type"] == NOT_FOUND and step.on_not_found and not call.get("fallback"):
            fb = step.on_not_found
            call = {**call, "tool": fb.tool, "args": resolve_args(fb.args, w.scope()), "extract": fb.extract, "fallback": True}
            result = run_tool(domain, call["tool"], call["args"])
        if not result["ok"]:
            return {"error": {**result["error"], "step": call["step"], "tool": call["tool"],
                              "write": call["write"], "phase": call["phase"], "args": call["args"]},
                    "current_call": call}
        value = wf.store_result(w, call, result["data"])
        wf.after_tool(w, step, value)
        return {"results": w.results, "slots": w.slots, "retry_count": 0, "error": None, "current_call": None}

    # -------------------------------------------------------------- 8. validation
    def validation(state: AgentState) -> dict:
        domain, call = state["domain"], dict(state["current_call"])
        wf = WORKFLOWS[domain]
        w = Work.from_state(state)
        result = run_tool(domain, call["tool"], call["args"])
        if not result["ok"]:
            return {"error": {**result["error"], "step": call["step"], "tool": call["tool"],
                              "write": False, "phase": "validate", "args": call["args"]}}
        record = result["data"][wf.record_key]
        w.results["validation"] = result["data"]
        log.info("VERIFIED %s %s", wf.record_key, record)
        data = {"booking": record}
        if w.notes:
            data["notes"] = w.notes
        return {"results": w.results, "stage": COMPLETED, "booking_status": "confirmed", "booking": record,
                "pending_action": None, "confirmed": False, "retry_count": 0, "error": None,
                "response_kind": "success", "response_data": data, "next_action": "respond"}

    # ------------------------------------------------------- 9. error handling
    def error_handling(state: AgentState) -> dict:
        err, wf = state["error"], WORKFLOWS[state["domain"]]
        call = state.get("current_call") or {}
        w = Work.from_state(state)
        retries, replans = state.get("retry_count", 0), state.get("replans", 0)
        etype = err["type"]
        log.warning("error handling: type=%s tool=%s retries=%d", etype, err.get("tool"), retries)

        def out(route: str, **extra: Any) -> dict:
            return {**w.to_update(), "error": None, "error_route": route, **extra}

        if etype == TRANSIENT:
            if retries < settings.max_retries:
                time.sleep(settings.retry_backoff * (retries + 1))
                route = "retry_validate" if err["phase"] == "validate" else "retry_tool"
                log.info("retrying (%d/%d) %s with the same idempotency key", retries + 1, settings.max_retries, err["tool"])
                return {"retry_count": retries + 1, "error": None, "error_route": route}
            attempts = retries + 1
            if err["phase"] == "execute":
                # The write may have committed before the failure: reconcile before reporting.
                vstep = next(s for s in wf.playbook.steps if s.type == "validate")
                rec = run_tool(state["domain"], vstep.tool, {"idempotency_key": (w.pending or {}).get("idempotency_key")})
                if rec["ok"]:
                    w.results[call["store"]] = rec["data"][wf.record_key]
                    log.warning("write had actually committed; continuing to verification")
                    return out("replan", retry_count=0)
                w.stage, w.booking_status, w.pending, w.confirmed = FAILED, "failed", None, False
                w.respond("error_exhausted_write", attempts=attempts)
            elif err["phase"] == "validate":
                booking = w.results.get(next(s for s in wf.playbook.steps if s.write).store) or {}
                w.stage, w.booking_status = FAILED, "unverified"
                w.respond("validation_failed", reason="the verification service is unavailable",
                          reference=booking.get("appointment_id") or booking.get("order_id", ""))
            else:
                w.respond("error_exhausted_read", action="complete that step")
            return out("respond")

        if etype == INVALID_INPUT:
            slot = _slot_for_field(wf, err)
            if slot and replans < MAX_REPLANS:
                _drop_slot(wf, w, slot)
                w.notes.append(err["message"])
                return out("replan", replans=replans + 1)
        elif etype in (CONFLICT, UNAVAILABLE) and replans < MAX_REPLANS:
            for key in wf.conflict_invalidates:
                w.results.pop(key, None)
            w.pending, w.confirmed, w.stage, w.booking_status = None, False, COLLECTING, "none"
            w.notes.append(wf.conflict_note(err))
            return out("replan", replans=replans + 1)
        elif etype == VALIDATION_FAILED:
            record_id = err.get("details", {}).get("appointment_id") or err.get("details", {}).get("order_id", "")
            w.stage, w.booking_status = FAILED, "failed"
            w.respond("validation_failed", reason="; ".join(err.get("details", {}).get("problems", [])) or err["message"],
                      reference=record_id)
            return out("respond")

        w.stage = w.stage if w.stage != AWAITING_CONFIRMATION else COLLECTING
        if err.get("write"):
            w.booking_status, w.pending, w.confirmed = "failed", None, False
        w.respond("error", message=err["message"])
        return out("respond")

    # ------------------------------------------------- 10. response generation
    def response_generation(state: AgentState) -> dict:
        kind = state.get("response_kind") or "help_generic"
        data = dict(state.get("response_data") or {})
        wf = WORKFLOWS.get(state.get("domain", ""))
        if kind == "out_of_scope":
            data["environment_label"] = {"clinic": "clinic", "florist": "florist"}.get(data.get("environment_label"), "")
        if wf:
            text = wf.render(kind, data, state)
        elif kind in GENERIC_MESSAGES:
            text = safe_format(GENERIC_MESSAGES[kind], **data)
        else:
            text = GENERIC_MESSAGES["help_generic"]
        awaiting = data.get("slots", []) if kind == "ask" else (["confirmation"] if kind == "confirm_request" else [])
        log.info("reply kind=%s awaiting=%s", kind, awaiting)
        return {"messages": [AIMessage(content=text)], "response": text, "awaiting": awaiting}

    # ---------------------------------------------------------------- wiring
    g = StateGraph(AgentState)
    g.add_node("intent_detection", intent_detection)
    g.add_node("environment_context", environment_context)
    g.add_node("domain_routing", domain_routing)
    for wf in WORKFLOWS.values():
        g.add_node(wf.node_name, make_workflow_node(wf))
    g.add_node("information_collection", information_collection)
    g.add_node("tool_execution", tool_execution)
    g.add_node("validation", validation)
    g.add_node("error_handling", error_handling)
    g.add_node(RESPOND, response_generation)

    g.add_edge(START, "intent_detection")
    g.add_edge("intent_detection", "environment_context")
    g.add_edge("environment_context", "domain_routing")

    planner_nodes = list(node_of.values())
    g.add_conditional_edges("domain_routing", lambda s: s["route"], {RESPOND: RESPOND, **{n: n for n in planner_nodes}})

    after_plan = {"collect": "information_collection", "tool": "tool_execution", "validate": "validation", "respond": RESPOND}
    for n in planner_nodes:
        g.add_conditional_edges(n, lambda s: s["next_action"], after_plan)

    def planner_of(s: AgentState) -> str:
        return node_of[s["domain"]]

    g.add_edge("information_collection", RESPOND)
    g.add_conditional_edges(
        "tool_execution", lambda s: "error_handling" if s.get("error") else planner_of(s),
        {"error_handling": "error_handling", **{n: n for n in planner_nodes}},
    )
    g.add_conditional_edges(
        "validation", lambda s: "error_handling" if s.get("error") else RESPOND,
        {"error_handling": "error_handling", RESPOND: RESPOND},
    )
    g.add_conditional_edges(
        "error_handling",
        lambda s: {"retry_tool": "tool_execution", "retry_validate": "validation", "replan": planner_of(s)}.get(s["error_route"], RESPOND),
        {"tool_execution": "tool_execution", "validation": "validation", RESPOND: RESPOND, **{n: n for n in planner_nodes}},
    )
    g.add_edge(RESPOND, END)
    return g.compile(checkpointer=checkpointer)


# ----------------------------------------------------------------- helpers
def _slot_for_field(wf: BaseWorkflow, err: dict) -> str | None:
    field = (err.get("details") or {}).get("field")
    if not field or not err.get("step"):
        return None
    step = wf.playbook.step(err["step"])
    ref = step.args.get(field)
    if isinstance(ref, str) and ref.startswith("$slots."):
        return ref.split(".", 1)[1]
    return None


def _drop_slot(wf: BaseWorkflow, w: Work, slot: str) -> None:
    w.slots.pop(slot, None)
    for key in wf.playbook.slots[slot].invalidates:
        w.results.pop(key, None)
    w.pending, w.confirmed, w.booking_status = None, False, "none"
    w.stage = COLLECTING
