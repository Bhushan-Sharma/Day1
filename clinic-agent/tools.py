"""Tool definitions the model can call, plus the dispatcher that runs them."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import clinic_backend as clinic

TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_specialties",
        "description": "List the clinic's departments and which doctors work in each. "
                       "Use when the patient is unsure who to see.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "find_doctors",
        "description": "Look up doctors by specialty or by (partial) name.",
        "input_schema": {
            "type": "object",
            "properties": {
                "specialty": {"type": "string", "description": "e.g. 'Pediatrics', 'General'"},
                "name": {"type": "string", "description": "Part of a doctor's name, e.g. 'Rao'"},
            },
        },
    },
    {
        "name": "find_available_slots",
        "description": "Find open appointment slots, soonest first. Always call this before booking; "
                       "never invent a time. Returns slot_id values needed by book_appointment.",
        "input_schema": {
            "type": "object",
            "properties": {
                "specialty": {"type": "string"},
                "doctor_name": {"type": "string"},
                "date_from": {"type": "string", "description": "YYYY-MM-DD, inclusive"},
                "date_to": {"type": "string", "description": "YYYY-MM-DD, inclusive"},
                "part_of_day": {"type": "string", "enum": ["morning", "afternoon"]},
                "limit": {"type": "integer", "description": "Max slots to return (default 12)"},
            },
        },
    },
    {
        "name": "book_appointment",
        "description": "Reserve a specific slot for a patient. Only call after the patient has "
                       "confirmed the exact doctor, date and time, and you have their name and phone.",
        "input_schema": {
            "type": "object",
            "properties": {
                "slot_id": {"type": "integer", "description": "From find_available_slots"},
                "patient_name": {"type": "string"},
                "phone": {"type": "string", "description": "Contact number for the reminder"},
                "reason": {"type": "string", "description": "Short reason for the visit"},
            },
            "required": ["slot_id", "patient_name", "phone"],
        },
    },
    {
        "name": "verify_caller",
        "description": "Prove the caller owns a booking BEFORE reading it back or changing it. "
                       "Pass the phone number plus either the name the booking is under or the "
                       "booking reference. lookup_appointments, cancel_appointment and "
                       "reschedule_appointment are refused until this succeeds.",
        "input_schema": {
            "type": "object",
            "properties": {
                "phone": {"type": "string"},
                "patient_name": {"type": "string", "description": "Name the booking is under"},
                "reference": {"type": "string", "description": "e.g. APT-261211-00042"},
            },
            "required": ["phone"],
        },
    },
    {
        "name": "lookup_appointments",
        "description": "List the verified caller's appointments. Requires verify_caller first; results are always scoped to the verified number.",
        "input_schema": {
            "type": "object",
            "properties": {
                "phone": {"type": "string"},
                "reference": {"type": "string", "description": "e.g. APT-261211-00042"},
                "include_inactive": {"type": "boolean",
                                     "description": "Also return cancelled/superseded bookings"},
            },
        },
    },
    {
        "name": "cancel_appointment",
        "description": "Cancel a confirmed appointment by its reference. Confirm with the patient first.",
        "input_schema": {
            "type": "object",
            "properties": {"reference": {"type": "string"}},
            "required": ["reference"],
        },
    },
    {
        "name": "reschedule_appointment",
        "description": "Move an existing appointment to a new open slot found with find_available_slots.",
        "input_schema": {
            "type": "object",
            "properties": {
                "reference": {"type": "string"},
                "new_slot_id": {"type": "integer"},
            },
            "required": ["reference", "new_slot_id"],
        },
    },
]

HANDLERS = {
    "list_specialties": clinic.list_specialties,
    "find_doctors": clinic.find_doctors,
    "find_available_slots": clinic.find_available_slots,
    "book_appointment": clinic.book_appointment,
    "verify_caller": clinic.verify_caller,
    "lookup_appointments": clinic.lookup_appointments,
    "cancel_appointment": clinic.cancel_appointment,
    "reschedule_appointment": clinic.reschedule_appointment,
}

# Tools that change state -- a human must approve these before they run.
WRITE_TOOLS = {"book_appointment", "cancel_appointment", "reschedule_appointment"}
# Tools that expose or alter an existing booking -- blocked until verify_caller passes.
IDENTIFIED_TOOLS = {"lookup_appointments", "cancel_appointment", "reschedule_appointment"}


def run_tool(name: str, args: dict[str, Any], guard: Any | None = None) -> dict[str, Any]:
    """Dispatch one tool call. If a Guard is supplied, every call passes through it:
    arguments are validated and normalised, identity/rate/duplicate rules are applied,
    and the call is written to the audit log. Without a guard the backend rules still
    hold -- the guard adds the policy the backend cannot see (who is on the phone)."""
    handler = HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": "unknown_tool", "message": f"No tool named {name}."}

    if guard is not None:
        blocked = guard.before_tool(name, args)
        if blocked is not None:
            guard.audit(name, args, blocked)
            return blocked
    try:
        result = handler(**args)
    except TypeError as exc:
        result = {"ok": False, "error": "bad_arguments", "message": str(exc)}
    except Exception as exc:                       # keep the loop alive; let the model recover
        result = {"ok": False, "error": "tool_failed", "message": f"{type(exc).__name__}: {exc}"}
    if guard is not None:
        result = guard.after_tool(name, args, result)
    return result


def date_context() -> str:
    today = date.today()
    return (
        f"Today is {today.strftime('%A, %d %B %Y')} ({today.isoformat()}). "
        f"Tomorrow is {(today + timedelta(days=1)).isoformat()}. "
        "The clinic is open Monday to Friday, 09:00-17:00, closed 13:00-14:00 for lunch. "
        "Appointments are 30 minutes."
    )
