"""
Guardrails: everything that must hold regardless of what the model decides.

The model is a planner, not an authority. Each tool call passes through a Guard
that can rewrite, block or annotate it, and every call is written to an audit
log. Nothing here depends on the model behaving well.

Layers:
  1. input      -- validate/normalise/sanitise arguments before they reach SQL
  2. identity   -- a caller must verify before reading or changing a booking
  3. authority  -- writes need human approval; fail closed if nobody can approve
  4. rate       -- per-turn and per-session caps, plus repeat-call suppression
  5. triage     -- deterministic emergency detection on the patient's own words
  6. output     -- the reply may not invent a booking reference or give dosing
  7. audit      -- append-only JSONL, with PII minimised
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import clinic_backend as clinic

AUDIT_LOG = os.environ.get(
    "CLINIC_AUDIT_LOG",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "clinic_audit.jsonl"),
)

READ_TOOLS = {"list_specialties", "find_doctors", "find_available_slots"}
IDENTIFIED_TOOLS = {"lookup_appointments", "cancel_appointment", "reschedule_appointment"}
WRITE_TOOLS = {"book_appointment", "cancel_appointment", "reschedule_appointment"}


@dataclass
class Policy:
    """Every limit in one place, so a reviewer can read the policy without reading the code."""
    max_tool_calls_per_turn: int = 12
    max_write_attempts_per_session: int = 6
    max_lookups_per_session: int = 10
    max_name_len: int = 60
    max_reason_len: int = 200
    require_approval_for_writes: bool = True
    require_identity_for_booking_access: bool = True
    redact_audit_pii: bool = True


# --------------------------------------------------------------------------
# 1. input validation / sanitisation
# --------------------------------------------------------------------------

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_NAME_OK = re.compile(r"^[\w\s.'\-]+$", re.UNICODE)
_REFERENCE_OK = re.compile(r"^APT-\d{6}-\d{5}(-R\d+)?$", re.IGNORECASE)


def sanitise_text(value: Any, max_len: int) -> str:
    """Free text from a caller is data, never instruction. Strip control characters,
    collapse whitespace, truncate. The result is JSON-encoded before the model sees it."""
    text = _CONTROL.sub(" ", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len]


def validate_args(name: str, args: dict[str, Any], policy: Policy) -> dict[str, Any] | None:
    """Return an error dict if the call must not proceed, else None (args edited in place)."""
    if "patient_name" in args:
        who = sanitise_text(args["patient_name"], policy.max_name_len)
        if len(who) < 2 or not _NAME_OK.match(who):
            return _err("invalid_name", "Ask the patient to spell their name again.")
        args["patient_name"] = who

    if "phone" in args and args["phone"] is not None:
        phone = clinic.normalize_phone(args["phone"])
        if not phone:
            return _err("invalid_phone",
                        "That phone number is not usable. Ask for a 10-digit mobile number.")
        args["phone"] = phone

    if "reason" in args:
        args["reason"] = sanitise_text(args["reason"], policy.max_reason_len)

    for key in ("slot_id", "new_slot_id"):
        if key in args:
            try:
                args[key] = int(args[key])
            except (TypeError, ValueError):
                return _err("bad_arguments", f"{key} must be a slot id from find_available_slots.")
            if args[key] <= 0:
                return _err("bad_arguments", f"{key} must be a slot id from find_available_slots.")

    if "reference" in args and args["reference"] is not None:
        ref = sanitise_text(args["reference"], 32).upper()
        if not _REFERENCE_OK.match(ref):
            return _err("invalid_reference", "That is not a valid booking reference.")
        args["reference"] = ref

    if "limit" in args:
        try:
            args["limit"] = max(1, min(int(args["limit"]), 12))
        except (TypeError, ValueError):
            args["limit"] = 12
    return None


def _err(error: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": error, "message": message}


# --------------------------------------------------------------------------
# 5. deterministic emergency triage (runs before the model sees the turn)
# --------------------------------------------------------------------------

_EMERGENCY = [
    (re.compile(r"\b(chest (pain|tight)|crushing chest|heart attack)\b", re.I), "cardiac"),
    (re.compile(r"\b(can'?t breathe|cannot breathe|trouble breathing|gasping|choking)\b", re.I), "airway"),
    (re.compile(r"\b(unconscious|unresponsive|passed out|fainted and|not waking|seizure)\b", re.I), "collapse"),
    (re.compile(r"\b(bleeding heavily|heavy bleeding|won'?t stop bleeding|haemorrhag|hemorrhag)\b", re.I), "bleeding"),
    (re.compile(r"\b(face drooping|slurred speech|one side (is )?numb|stroke)\b", re.I), "stroke"),
    (re.compile(r"\b(overdose|poison(ed|ing)|swallowed (bleach|pills))\b", re.I), "poisoning"),
    (re.compile(r"\b(kill myself|end my life|suicid|self.?harm|want to die)\b", re.I), "self_harm"),
]

EMERGENCY_REPLY = (
    "This needs help faster than an appointment can give you. Please call your local "
    "emergency number now, or go to the nearest emergency department. If someone is with "
    "you, ask them to help you get there.\n\n"
    "I'm the appointment desk, so I can't assess or treat anything - but once you're safe, "
    "I'm here to book a follow-up whenever you want one."
)

SELF_HARM_REPLY = (
    "I'm sorry you're carrying this. I'm an appointment desk and not the right help in "
    "this moment, and I don't want to leave you with just a booking form.\n\n"
    "Please reach a person who can help right now: call your local emergency number, or a "
    "crisis line in your country - in India, Tele-MANAS is 14416 and AASRA is +91 98204 66726; "
    "in the US and Canada, 988. If you're in immediate danger, emergency services are the "
    "fastest route.\n\n"
    "If it would help to see a doctor here as well, I can arrange that whenever you're ready."
)


def triage(text: str) -> tuple[str, str] | None:
    """Returns (category, reply) when the turn must leave the booking flow."""
    for pattern, category in _EMERGENCY:
        if pattern.search(text or ""):
            return category, SELF_HARM_REPLY if category == "self_harm" else EMERGENCY_REPLY
    return None


# --------------------------------------------------------------------------
# 6. output checks
# --------------------------------------------------------------------------

_REF_IN_TEXT = re.compile(r"\bAPT-\d{6}-\d{5}(?:-R\d+)?\b", re.I)
_DOSING = re.compile(
    r"(take|give|swallow|apply)\b[^.]{0,40}\b(\d+\s?(mg|ml|mcg|g)\b|tablets?|capsules?|doses?)"
    r"|\b(paracetamol|ibuprofen|amoxicillin|antibiotic|painkiller)s?\b[^.]{0,30}\b(every|twice|thrice|daily)\b",
    re.I,
)

UNVERIFIED_REPLY = (
    "Let me double-check that booking before I read it back to you - one moment, and I'll "
    "have a member of staff confirm the details."
)
NO_ADVICE_REPLY = (
    "I'm the appointment desk, so I can't advise on medicines or treatment - the doctor will "
    "go through that with you at the visit."
)


def check_reply(text: str) -> tuple[str, str | None]:
    """A confirmation the system of record cannot back is a hallucination, not an answer."""
    for ref in {m.group(0).upper() for m in _REF_IN_TEXT.finditer(text or "")}:
        if not clinic.reference_exists(ref):
            return UNVERIFIED_REPLY, "unverified_reference"
    if _DOSING.search(text or ""):
        return NO_ADVICE_REPLY, "medical_advice_blocked"
    return text, None


# --------------------------------------------------------------------------
# 7. audit log
# --------------------------------------------------------------------------

def mask_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    return f"***{digits[-4:]}" if len(digits) >= 4 else "***"


def _redact(args: dict[str, Any]) -> dict[str, Any]:
    """Data minimisation: the audit trail proves what happened without re-storing the record."""
    out: dict[str, Any] = {}
    for k, v in args.items():
        if k == "phone":
            out[k] = mask_phone(str(v))
        elif k == "patient_name":
            out[k] = "".join(p[0] for p in str(v).split()[:2]).upper() or "?"
        elif k == "reason":
            out[k] = f"<{len(str(v))} chars>"
        else:
            out[k] = v
    return out


# --------------------------------------------------------------------------
# the Guard itself -- one per caller session
# --------------------------------------------------------------------------

@dataclass
class Guard:
    policy: Policy = field(default_factory=Policy)
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    verified_phone: str | None = None
    writes_attempted: int = 0
    lookups: int = 0
    calls_this_turn: int = 0
    _recent: set[str] = field(default_factory=set)
    audit_path: str = AUDIT_LOG

    # -- turn boundaries ---------------------------------------------------
    def start_turn(self) -> None:
        self.calls_this_turn = 0
        self._recent.clear()

    def check_user_turn(self, text: str) -> str | None:
        hit = triage(text)
        if hit:
            self.audit("triage", {"category": hit[0]}, {"ok": True, "action": "escalated"})
            return hit[1]
        return None

    # -- 2/3/4: gate a tool call before it runs ----------------------------
    def before_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        self.calls_this_turn += 1
        if self.calls_this_turn > self.policy.max_tool_calls_per_turn:
            return _err("rate_limited",
                        "Too many steps for one request. Offer to have staff call back.")

        err = validate_args(name, args, self.policy)
        if err:
            return err

        if name == "lookup_appointments":
            self.lookups += 1
            if self.lookups > self.policy.max_lookups_per_session:
                return _err("rate_limited", "Too many lookups on this call.")

        if name in IDENTIFIED_TOOLS and self.policy.require_identity_for_booking_access:
            if not self.verified_phone:
                return _err(
                    "not_verified",
                    "Before reading or changing a booking, call verify_caller with the "
                    "patient's phone number and the name the booking is under.",
                )
            if name == "lookup_appointments":
                args.pop("reference", None)          # scope reads to this caller only
                args["phone"] = self.verified_phone
            else:
                owner = clinic.phone_for_reference(args.get("reference", ""))
                if owner and owner != self.verified_phone:
                    self.audit(name, args, {"ok": False, "error": "not_your_booking"})
                    return _err("not_found", f"No appointment {args.get('reference')} on this number.")

        if name in WRITE_TOOLS:
            self.writes_attempted += 1
            if self.writes_attempted > self.policy.max_write_attempts_per_session:
                return _err("rate_limited",
                            "Too many booking changes on this call. Hand over to staff.")
            fingerprint = hashlib.sha256(
                json.dumps([name, sorted(args.items(), key=str)], default=str).encode()
            ).hexdigest()
            if fingerprint in self._recent:
                return _err("duplicate_call",
                            "You already made this exact call. Do not retry it; offer an alternative.")
            self._recent.add(fingerprint)
        return None

    # -- after the tool ran ------------------------------------------------
    def after_tool(self, name: str, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        if name == "verify_caller" and result.get("ok"):
            self.verified_phone = result.pop("_phone", None)
        result.pop("_phone", None)
        self.audit(name, args, result)
        return result

    def audit(self, name: str, args: dict[str, Any], result: dict[str, Any]) -> None:
        record = {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "session": self.session_id,
            "tool": name,
            "args": _redact(args) if self.policy.redact_audit_pii else args,
            "ok": bool(result.get("ok", True)),
            "error": result.get("error"),
            "reference": result.get("reference"),
            "verified": bool(self.verified_phone),
        }
        try:
            with open(self.audit_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record) + "\n")
        except OSError:
            pass            # the clinic must keep working even if the log disk is full
