"""Clinic tools. Registered under environment "clinic" only."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from ...core.booking_flow import commit_precheck, create_pending, previously_committed, record_commit
from ...core.tools import Tool, ToolContext, fail, ok
from ...integrations import ApiError
from ...validation import normalize_phone, parse_date, parse_datetime, require_str
from .client import ClinicApiClient
from .validation import MAX_DAYS_AHEAD, MAX_RANGE_DAYS, age_on, validate_new_patient, validate_slot_start

ENV = "clinic"
MAX_SLOTS_RETURNED = 24


def _client(ctx: ToolContext) -> ClinicApiClient:
    return ctx.clients[ENV]


def _api_fail(exc: ApiError, **extra: Any) -> Dict[str, Any]:
    if exc.retryable:
        return fail(
            "backend_unavailable",
            "The clinic system is temporarily unavailable. Tell the user, and offer to try again shortly. "
            f"({exc.message})",
            retryable=True,
            **extra,
        )
    return fail(exc.code, exc.message, retryable=False, details=exc.details, **extra)


def _verified_patients(ctx: ToolContext) -> Dict[str, dict]:
    return ctx.session.memory.setdefault("clinic_verified_patients", {})


async def _alternatives(ctx: ToolContext, appointment_type_id: str, day: str, provider_id: Optional[str]) -> List[dict]:
    """Fresh availability used when a chosen slot is gone."""
    client = _client(ctx)
    try:
        if provider_id:
            same = await client.availability(appointment_type_id, day, provider_id=provider_id)
            if same["slots"]:
                return same["slots"][:8]
        anyone = await client.availability(appointment_type_id, day)
        return anyone["slots"][:8]
    except ApiError:
        return []


# --------------------------------------------------------------------------- read tools
async def get_clinic_appointment_types(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    try:
        data = await _client(ctx).appointment_types()
    except ApiError as exc:
        return _api_fail(exc)
    return ok(data["appointment_types"])


async def get_clinic_providers(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    try:
        data = await _client(ctx).providers(args.get("specialty"), args.get("appointment_type_id"))
    except ApiError as exc:
        return _api_fail(exc)
    providers = data["providers"]
    query = (args.get("name_query") or "").lower().replace("dr.", "").replace("dr ", "").strip()
    if query:
        providers = [p for p in providers if all(part in p["name"].lower() for part in query.split())]
        if not providers:
            return ok([], note=f"No provider matches '{args.get('name_query')}'. Offer the list of providers instead.")
        if len(providers) > 1:
            return ok(providers, note="Several providers match; ask the user which one they mean.")
    return ok(providers)


async def get_clinic_availability(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    errors: List[str] = []
    type_id = require_str(args, "appointment_type_id", errors)
    d_from = parse_date(args.get("date"), "date", errors)
    d_to = parse_date(args["date_to"], "date_to", errors) if args.get("date_to") else d_from
    if errors:
        return fail("invalid_arguments", " ".join(errors))
    today = ctx.clock.now().date()
    if d_to < today:
        return fail("date_in_past", f"{d_to.isoformat()} is in the past (today is {today.isoformat()}).")
    d_from = max(d_from, today)
    if d_from > today + timedelta(days=MAX_DAYS_AHEAD):
        return fail("outside_booking_window", f"Appointments can be booked at most {MAX_DAYS_AHEAD} days ahead.")
    if (d_to - d_from).days > MAX_RANGE_DAYS:
        d_to = d_from + timedelta(days=MAX_RANGE_DAYS)
    try:
        data = await _client(ctx).availability(type_id, d_from.isoformat(), d_to.isoformat(), args.get("provider_id"))
    except ApiError as exc:
        return _api_fail(exc)
    slots = data["slots"]
    result = {
        "appointment_type_id": type_id,
        "date_from": data["date_from"],
        "date_to": data["date_to"],
        "provider_id": args.get("provider_id"),
        "total_available": len(slots),
        "slots": slots[:MAX_SLOTS_RETURNED],
    }
    if not slots:
        return ok(result, note="No availability in this range. Offer another date, a wider range or another provider.")
    if len(slots) > MAX_SLOTS_RETURNED:
        result["note"] = "List truncated; narrow by provider or date if the user needs more options."
    return ok(result)


async def get_patient_details(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    errors: List[str] = []
    dob = parse_date(args.get("date_of_birth"), "date_of_birth", errors)
    if not args.get("phone") and not args.get("email"):
        errors.append("Provide phone or email together with date_of_birth.")
    if errors:
        return fail("invalid_arguments", " ".join(errors))
    phone = args.get("phone")
    if phone:
        phone, _ = normalize_phone(phone)
    try:
        data = await _client(ctx).lookup_patient(dob.isoformat(), phone=phone, email=args.get("email"))
    except ApiError as exc:
        return _api_fail(exc)
    if not data.get("found"):
        return ok({"found": False}, note="No existing record. Collect new-patient details: full name, date of birth, phone (email optional).")
    patient = data["patient"]
    _verified_patients(ctx)[patient["id"]] = patient
    return ok(
        {
            "found": True,
            "patient_id": patient["id"],
            "full_name": patient["full_name"],
            "date_of_birth": patient["date_of_birth"],
        }
    )


async def get_clinic_booking_status(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    errors: List[str] = []
    appointment_id = require_str(args, "appointment_id", errors)
    if errors:
        return fail("invalid_arguments", " ".join(errors))
    try:
        data = await _client(ctx).get_appointment(appointment_id)
    except ApiError as exc:
        return _api_fail(exc)
    return ok(data["appointment"])


# --------------------------------------------------------------------------- prepare / commit
async def prepare_clinic_appointment(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    errors: List[str] = []
    missing: List[str] = []
    for key in ("provider_id", "appointment_type_id", "start"):
        if not args.get(key):
            missing.append(key)
    provider_id = args.get("provider_id")
    type_id = args.get("appointment_type_id")
    start = parse_datetime(args["start"], "start", errors) if args.get("start") else None

    patient_id = args.get("patient_id")
    new_patient = args.get("new_patient")
    patient: Optional[dict] = None
    if patient_id:
        patient = _verified_patients(ctx).get(patient_id)
        if not patient:
            errors.append("patient_id must come from a successful get_patient_details lookup in this conversation.")
    elif new_patient:
        np_errors, cleaned = validate_new_patient(new_patient, ctx.clock.now().date())
        errors.extend(np_errors)
        new_patient = cleaned
    else:
        missing.append("patient (existing patient lookup or new patient details)")

    if start:
        errors.extend(validate_slot_start(start, ctx.clock.now()))
    if missing or errors:
        return fail(
            "missing_or_invalid_information",
            "Cannot prepare the appointment yet.",
            missing_fields=missing,
            validation_errors=errors,
            instruction="Ask the user only for the missing/invalid items, then call this tool again.",
        )

    client = _client(ctx)
    try:
        types = {t["id"]: t for t in (await client.appointment_types())["appointment_types"]}
        providers = {p["id"]: p for p in (await client.providers())["providers"]}
    except ApiError as exc:
        return _api_fail(exc)
    appt_type = types.get(type_id)
    provider = providers.get(provider_id)
    if not appt_type:
        return fail("unknown_appointment_type", f"'{type_id}' is not a valid appointment type.", valid=list(types))
    if not provider:
        return fail("unknown_provider", f"'{provider_id}' is not a valid provider.", valid=list(providers))
    if provider["specialty"] not in appt_type["specialties"]:
        return fail(
            "provider_type_mismatch",
            f"{provider['name']} ({provider['specialty']}) does not offer {appt_type['name']}.",
        )

    dob_str = patient["date_of_birth"] if patient else new_patient["date_of_birth"]
    max_age = appt_type.get("max_patient_age")
    if max_age is not None and age_on(date.fromisoformat(dob_str), start.date()) > max_age:
        return fail("patient_age_not_eligible", f"{appt_type['name']} is only for patients aged {max_age} or younger.")

    # Re-check live availability for the exact slot right before summarising.
    start_iso = start.isoformat(timespec="minutes")
    try:
        live = await client.availability(type_id, start.date().isoformat(), provider_id=provider_id)
    except ApiError as exc:
        return _api_fail(exc)
    if not any(s["start"] == start_iso for s in live["slots"]):
        alternatives = await _alternatives(ctx, type_id, start.date().isoformat(), provider_id)
        return fail(
            "slot_unavailable",
            f"{start_iso} with {provider['name']} is not available.",
            alternative_slots=alternatives,
            instruction="Show these real alternatives and ask the user to choose another slot.",
        )

    payload: Dict[str, Any] = {
        "provider_id": provider_id,
        "appointment_type_id": type_id,
        "start": start_iso,
        "reason": (args.get("reason") or "").strip() or None,
    }
    if patient:
        payload["patient_id"] = patient["id"]
        patient_label = f"{patient['full_name']} (existing patient)"
    else:
        payload["new_patient"] = new_patient
        patient_label = f"{new_patient['full_name']} (new patient, DOB {new_patient['date_of_birth']})"
    end = start + timedelta(minutes=appt_type["duration_minutes"])
    summary = {
        "business": "Clinic appointment",
        "appointment_type": appt_type["name"],
        "provider": provider["name"],
        "date": start.strftime("%A, %d %B %Y"),
        "time": f"{start.strftime('%I:%M %p')} - {end.strftime('%I:%M %p')}",
        "patient": patient_label,
        "reason": payload["reason"] or "-",
    }
    pending = create_pending(ctx.session, ENV, payload, summary)
    return ok(
        {"pending_booking_id": pending.id, "summary": summary},
        instruction=(
            "Show this summary to the user and ask them to explicitly confirm. Do NOT call "
            "create_clinic_appointment until the user replies with a clear yes."
        ),
    )


async def create_clinic_appointment(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    pending_id = str(args.get("pending_booking_id") or "")
    already = previously_committed(ctx.session, pending_id)
    if already:
        return ok(already, duplicate_request=True, note="This appointment was already booked; no new booking was made.")
    blocked = commit_precheck(ctx.session, ENV, pending_id)
    if blocked:
        return blocked
    pending = ctx.session.pending
    try:
        data = await _client(ctx).create_appointment(pending.payload, pending.idempotency_key)
    except ApiError as exc:
        if exc.code == "slot_unavailable":
            ctx.session.pending = None
            alternatives = await _alternatives(
                ctx, pending.payload["appointment_type_id"], pending.payload["start"][:10], pending.payload["provider_id"]
            )
            return fail(
                "slot_unavailable",
                "The slot was taken before the booking could be completed. Nothing was booked.",
                alternative_slots=alternatives,
                instruction="Apologise, show these updated slots and ask the user to choose again.",
            )
        if exc.code == "duplicate_booking":
            ctx.session.pending = None
        return _api_fail(exc, booked=False)
    appointment = data["appointment"]
    record_commit(ctx.session, {"business": "clinic", **appointment})
    return ok(appointment, idempotent_replay=data.get("idempotent_replay", False))


# --------------------------------------------------------------------------- registration
_PATIENT_SCHEMA = {
    "type": "object",
    "properties": {
        "full_name": {"type": "string", "description": "Patient's first and last name."},
        "date_of_birth": {"type": "string", "description": "YYYY-MM-DD"},
        "phone": {"type": "string"},
        "email": {"type": "string", "description": "Optional."},
    },
    "required": ["full_name", "date_of_birth", "phone"],
}


def clinic_tools() -> List[Tool]:
    return [
        Tool(
            "get_clinic_appointment_types",
            "List the clinic's appointment types (id, name, duration, which specialties offer them, age limits).",
            {"type": "object", "properties": {}},
            get_clinic_appointment_types,
            ENV,
        ),
        Tool(
            "get_clinic_providers",
            "List clinic doctors/providers with specialty and working days. Filter by specialty, by "
            "appointment_type_id, or by name_query (e.g. 'Smith') to resolve a doctor the user named.",
            {
                "type": "object",
                "properties": {
                    "specialty": {"type": "string", "enum": ["general_practice", "pediatrics", "dermatology"]},
                    "appointment_type_id": {"type": "string"},
                    "name_query": {"type": "string"},
                },
            },
            get_clinic_providers,
            ENV,
        ),
        Tool(
            "get_clinic_availability",
            "Get REAL open appointment slots for an appointment type on a date (or date range up to 14 days), "
            "optionally for one provider. Only ever offer slots returned by this tool.",
            {
                "type": "object",
                "properties": {
                    "appointment_type_id": {"type": "string"},
                    "date": {"type": "string", "description": "YYYY-MM-DD (start of range)."},
                    "date_to": {"type": "string", "description": "Optional YYYY-MM-DD end of range."},
                    "provider_id": {"type": "string"},
                },
                "required": ["appointment_type_id", "date"],
            },
            get_clinic_availability,
            ENV,
        ),
        Tool(
            "get_patient_details",
            "Look up an existing patient record using date of birth plus phone or email. Returns patient_id "
            "if found. If not found, collect new-patient details instead.",
            {
                "type": "object",
                "properties": {
                    "date_of_birth": {"type": "string", "description": "YYYY-MM-DD"},
                    "phone": {"type": "string"},
                    "email": {"type": "string"},
                },
                "required": ["date_of_birth"],
            },
            get_patient_details,
            ENV,
        ),
        Tool(
            "prepare_clinic_appointment",
            "Validate a chosen slot and patient details against live clinic data and produce a booking "
            "summary + pending_booking_id. Does NOT book. Provide patient_id (from get_patient_details) "
            "OR new_patient. Reports exactly which information is missing or invalid.",
            {
                "type": "object",
                "properties": {
                    "provider_id": {"type": "string"},
                    "appointment_type_id": {"type": "string"},
                    "start": {"type": "string", "description": "Slot start exactly as returned, e.g. 2026-12-12T11:30"},
                    "patient_id": {"type": "string"},
                    "new_patient": _PATIENT_SCHEMA,
                    "reason": {"type": "string", "description": "Optional short reason for visit."},
                },
            },
            prepare_clinic_appointment,
            ENV,
        ),
        Tool(
            "create_clinic_appointment",
            "Book the prepared appointment. ONLY call after the user has seen the summary from "
            "prepare_clinic_appointment and explicitly confirmed (e.g. 'yes') in their latest message.",
            {
                "type": "object",
                "properties": {"pending_booking_id": {"type": "string"}},
                "required": ["pending_booking_id"],
            },
            create_clinic_appointment,
            ENV,
        ),
        Tool(
            "get_clinic_booking_status",
            "Get the current status/details of a clinic appointment by its id (e.g. APT-1A2B3C4D).",
            {
                "type": "object",
                "properties": {"appointment_id": {"type": "string"}},
                "required": ["appointment_id"],
            },
            get_clinic_booking_status,
            ENV,
        ),
    ]
