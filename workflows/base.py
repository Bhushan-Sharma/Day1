"""Generic playbook engine shared by all domains.

Per user turn the engine does two things:

``apply_turn``  merge the entities extracted by the LLM into the slots, validate/normalise
                them, invalidate anything that depended on a changed value, and interpret
                yes/no/cancel against the *pending confirmation*.
``plan``        walk the playbook from the top and stop at the first step that is not yet
                satisfied: ask the user, call a tool, validate, or request confirmation.

Domain subclasses only add what cannot be expressed as data: slot validators for catalogue
values, "select" handlers, wording, and reactions to specific tool results.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

import config
from parsing import (
    normalize_date, normalize_name, normalize_phone, normalize_quantity, normalize_time_pref,
)
from playbook import Playbook, SlotDef, Step, load_playbook, resolve_args, safe_format
from prompts import GENERIC_MESSAGES
from state import (
    AWAITING_CONFIRMATION, CANCELLED, COLLECTING, COMPLETED, EXECUTING, IDLE,
    START_INTENTS, TERMINAL_STAGES,
)
from tools import tool_names

log = logging.getLogger("workflow")

MAX_QUANTITY = 500


@dataclass
class Work:
    """Mutable working copy of the workflow part of the graph state for one node run."""

    slots: dict
    results: dict
    pending: dict | None
    confirmed: bool
    stage: str
    booking_status: str
    booking: dict | None
    intent: dict
    notes: list[str] = field(default_factory=list)
    info_only: bool = False
    # decisions
    next_action: str = "respond"
    current_step: str | None = None
    current_call: dict | None = None
    response_kind: str | None = None
    response_data: dict = field(default_factory=dict)
    done: bool = False  # a final directive (respond) was already chosen

    @classmethod
    def from_state(cls, state: dict) -> "Work":
        return cls(
            slots=dict(state.get("slots") or {}),
            results=dict(state.get("results") or {}),
            pending=dict(state["pending_action"]) if state.get("pending_action") else None,
            confirmed=bool(state.get("confirmed")),
            stage=state.get("stage") or IDLE,
            booking_status=state.get("booking_status") or "none",
            booking=state.get("booking"),
            intent=dict(state.get("intent") or {}),
            notes=list((state.get("response_data") or {}).get("notes", [])),
            info_only=(state.get("intent") or {}).get("intent") == "search_products",
        )

    def respond(self, kind: str, **data: Any) -> None:
        self.next_action, self.response_kind, self.response_data, self.done = "respond", kind, data, True

    def scope(self, state_ctx: dict | None = None) -> dict:
        return {"slots": self.slots, "results": self.results, "pending": self.pending or {}, "context": state_ctx or {}}

    def to_update(self) -> dict:
        data = dict(self.response_data)
        if self.notes:
            data["notes"] = list(self.notes)
        return {
            "slots": self.slots, "results": self.results, "pending_action": self.pending,
            "confirmed": self.confirmed, "stage": self.stage, "booking_status": self.booking_status,
            "booking": self.booking, "next_action": self.next_action, "current_step": self.current_step,
            "current_call": self.current_call, "response_kind": self.response_kind, "response_data": data,
        }


class BaseWorkflow:
    domain: str = ""
    node_name: str = ""
    identity_slots: tuple[str, ...] = ()
    identity_key: str = ""          # results key holding the patient/customer record
    record_key: str = ""            # key of the booking/order record in validation data
    profile_tool: str = ""          # tool used to load the app-context user
    profile_arg: str = ""

    def __init__(self) -> None:
        self.playbook: Playbook = load_playbook(self.domain)
        self.handlers: dict[str, Callable[[Work, Step], bool]] = self.make_handlers()
        self.playbook.validate_against(tool_names(self.domain), set(self.handlers))

    # ------------------------------------------------------------ extension points
    def make_handlers(self) -> dict[str, Callable[[Work, Step], bool]]:
        return {}

    def normalize_slot(self, name: str, sd: SlotDef, value: Any) -> tuple[Any, str | None]:
        return self.generic_normalize(sd.validator, value)

    def describe_pending(self, w: Work) -> str:
        raise NotImplementedError

    def other_text(self, w: Work) -> str:
        return ""

    def after_tool(self, w: Work, step: Step, value: Any) -> None:
        """Hook: react to a successful tool result (may set results['_directive'])."""

    def conflict_note(self, err: dict) -> str:
        return self.playbook.messages.get("conflict", err.get("message", ""))

    conflict_invalidates: tuple[str, ...] = ()

    # ------------------------------------------------------------------ validators
    @staticmethod
    def generic_normalize(validator: str, value: Any) -> tuple[Any, str | None]:
        v = str(value).strip() if not isinstance(value, (int, float)) else value
        if validator == "date":
            return normalize_date(str(v), config.today())
        if validator == "time":
            tp = normalize_time_pref(str(v))
            return (tp, None) if tp else (None, f"I couldn't understand the time \"{v}\". You can say morning, afternoon, or a time like 10:30.")
        if validator == "phone":
            p = normalize_phone(str(v))
            return (p, None) if p else (None, f"\"{v}\" doesn't look like a valid phone number.")
        if validator == "name":
            n = normalize_name(str(v))
            return (n, None) if n else (None, f"\"{v}\" doesn't look like a valid name.")
        if validator == "quantity":
            q = normalize_quantity(v)
            if q is None or not 1 <= q <= MAX_QUANTITY:
                return None, f"Please choose a quantity between 1 and {MAX_QUANTITY}."
            return q, None
        if validator == "address":
            s = str(v).strip()
            return (s, None) if len(s) >= 5 else (None, "That address looks too short — could you give the full delivery address?")
        s = str(v).strip()
        return (s, None) if s else (None, None)

    # ------------------------------------------------------------------ turn intake
    def entity_fields(self) -> list[str]:
        return [sd.from_intent for sd in self.playbook.slots.values() if sd.from_intent]

    def has_entities(self, intent: dict) -> bool:
        return any(intent.get(f) not in (None, "") for f in self.entity_fields())

    def reset(self, w: Work) -> None:
        """Start a fresh workflow, keeping who the user is."""
        w.slots = {k: v for k, v in w.slots.items() if k in self.identity_slots}
        w.results = {k: v for k, v in w.results.items() if k == self.identity_key}
        w.pending, w.confirmed, w.stage = None, False, IDLE
        w.booking_status, w.booking = "none", None

    def cancel(self, w: Work) -> None:
        self.reset(w)
        w.stage, w.booking_status = CANCELLED, "cancelled"
        w.respond("cancelled")

    def apply_turn(self, w: Work) -> None:
        it = w.intent
        intent, confirmation = it.get("intent"), it.get("confirmation", "none")
        entities = self.has_entities(it)

        if w.stage in TERMINAL_STAGES and (intent in START_INTENTS or entities):
            self.reset(w)  # a new request after a finished one
        if intent == "cancel_request":
            if w.stage == COMPLETED:
                w.respond("cannot_cancel", reference=(w.booking or {}).get("appointment_id") or (w.booking or {}).get("order_id", ""))
                return
            if w.stage in (COLLECTING, AWAITING_CONFIRMATION) or w.pending:
                self.cancel(w)
                return
        if intent == "provide_information" or intent == "unknown":
            if w.stage in (COLLECTING, AWAITING_CONFIRMATION) and not entities and confirmation == "none":
                w.notes.append("Sorry, I didn't quite catch that.")

        changed = self._merge(w)
        if changed:
            self._invalidate(w, changed)
            if w.stage == AWAITING_CONFIRMATION:
                w.stage = COLLECTING

        if w.pending and w.stage == AWAITING_CONFIRMATION and not changed:
            if confirmation == "yes":
                w.confirmed, w.stage = True, EXECUTING
                log.info("user confirmed pending %s", w.pending.get("tool"))
            elif confirmation == "no":
                self.cancel(w)
                return
        elif confirmation in ("yes", "no") and not w.pending and not changed and w.stage in (IDLE, *TERMINAL_STAGES):
            w.respond("nothing_pending")
            return

        if w.stage == IDLE and (intent in START_INTENTS or changed):
            w.stage = COLLECTING

    def _merge(self, w: Work) -> set[str]:
        changed: set[str] = set()
        context_identity = (w.results.get(self.identity_key) or {}).get("_source") == "context"
        for name, sd in self.playbook.slots.items():
            if not sd.from_intent:
                continue
            raw = w.intent.get(sd.from_intent)
            if raw in (None, ""):
                continue
            if context_identity and name in self.identity_slots:
                continue  # the application already told us who the user is
            value, err = self.normalize_slot(name, sd, raw)
            if err:
                w.notes.append(err)
                continue
            if value is None:
                continue
            if w.slots.get(name) != value:
                w.slots[name] = value
                changed.add(name)
        return changed

    def _invalidate(self, w: Work, changed: set[str]) -> None:
        for name in changed:
            for key in self.playbook.slots[name].invalidates:
                w.results.pop(key, None)
        if w.pending or w.confirmed:
            log.info("slots %s changed -> pending confirmation discarded", sorted(changed))
        w.pending, w.confirmed = None, False
        if w.booking_status == "pending_confirmation":
            w.booking_status = "none"

    # ------------------------------------------------------------------ planning
    def _done(self, step: Step, w: Work) -> bool:
        t = step.type
        if t == "understand":
            return True
        if step.skip_if_result and step.skip_if_result in w.results:
            return True
        if t == "collect":
            return all(s in w.slots for s in step.slots if not self.playbook.slots[s].optional)
        if t in ("tool", "select", "validate"):
            return bool(step.store) and step.store in w.results
        if t == "confirm":
            return bool(w.pending and w.confirmed)
        return False  # respond

    def plan(self, w: Work) -> None:
        directive = w.results.pop("_directive", None)
        if directive:
            w.respond(directive["kind"], **directive.get("data", {}))
            return
        if w.done:
            return
        if w.stage in (IDLE,):
            w.stage = COLLECTING
        for step in self.playbook.steps:
            if self._done(step, w):
                continue
            if self.dispatch(step, w) != "continue":
                return
        w.respond("success", booking=w.booking)

    def dispatch(self, step: Step, w: Work) -> str:
        t = step.type
        w.current_step = step.id
        if t == "collect":
            missing = [s for s in step.slots if s not in w.slots and not self.playbook.slots[s].optional]
            w.next_action, w.response_kind, w.response_data = "collect", "ask", {"slots": missing}
            return "stop"
        if t in ("tool", "validate"):
            if step.use_pending and w.pending:
                args = dict(w.pending["args"])
            else:
                args = resolve_args(step.args, w.scope())
            w.current_call = {
                "step": step.id, "tool": step.tool, "args": args, "write": step.write,
                "phase": "validate" if t == "validate" else ("execute" if step.write else "read"),
                "store": step.store, "extract": step.extract,
            }
            w.next_action = "validate" if t == "validate" else "tool"
            return "stop"
        if t == "select":
            handled = self.handlers[step.handler](w, step)
            return "stop" if handled else "continue"
        if t == "confirm":
            return self._request_confirmation(step, w)
        w.respond("success", booking=w.booking)
        return "stop"

    def _request_confirmation(self, step: Step, w: Work) -> str:
        if not w.pending:
            exec_step = self.playbook.step(step.for_step)
            w.pending = {"idempotency_key": uuid.uuid4().hex, "tool": exec_step.tool, "args": {}}
            w.pending["args"] = resolve_args(exec_step.args, w.scope())
            w.pending["summary"] = self.describe_pending(w)
            log.info("pending confirmation created for %s", exec_step.tool)
        w.confirmed = False
        w.stage, w.booking_status = AWAITING_CONFIRMATION, "pending_confirmation"
        w.respond("confirm_request", summary=w.pending["summary"], other=self.other_text(w))
        return "stop"

    # ------------------------------------------------------------------ tool results
    def store_result(self, w: Work, call: dict, data: dict) -> Any:
        value = data.get(call["extract"]) if call.get("extract") else data
        if call.get("store"):
            w.results[call["store"]] = value
        return value

    # ------------------------------------------------------------------ rendering
    def ask_text(self, missing: list[str]) -> str:
        sds = self.playbook.slots
        if len(missing) == 1:
            return sds[missing[0]].prompt
        bullets = "\n".join(f"- {sds[m].label or m}" for m in missing)
        return f"I just need a few details:\n{bullets}"

    def render(self, kind: str, data: dict, state: dict) -> str:
        msgs = self.playbook.messages
        notes = data.get("notes") or []
        prefix = ("\n".join(notes) + "\n\n") if notes else ""
        if kind == "ask":
            body = data.get("question") or self.ask_text(data.get("slots", []))
        elif kind == "help":
            body = msgs.get("help", GENERIC_MESSAGES["help_generic"])
        elif kind == "nothing_pending":
            body = GENERIC_MESSAGES["nothing_pending"]
        elif kind == "cannot_cancel":
            body = ("That booking is already confirmed, and I can't cancel confirmed bookings yet. "
                    f"Please contact us directly (reference {data.get('reference', '')}).")
        elif kind == "error":
            body = GENERIC_MESSAGES["error"].format(message=data.get("message", ""))
        elif kind in msgs:
            body = safe_format(msgs[kind], **data)
        else:
            body = safe_format(GENERIC_MESSAGES.get(kind, GENERIC_MESSAGES["error"]), **data)
        return prefix + body
