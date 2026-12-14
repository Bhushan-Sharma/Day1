"""Flourish tools. Registered under environment "flourish" only."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List

from ...core.booking_flow import commit_precheck, create_pending, previously_committed, record_commit
from ...core.tools import Tool, ToolContext, fail, ok
from ...integrations import ApiError
from ...validation import parse_date, require_str, validate_email
from .client import FlourishApiClient
from .validation import MAX_DAYS_AHEAD, MAX_RANGE_DAYS, validate_new_customer, validate_seats, validate_session_start

ENV = "flourish"
MAX_SESSIONS_RETURNED = 30


def _client(ctx: ToolContext) -> FlourishApiClient:
    return ctx.clients[ENV]


def _api_fail(exc: ApiError, **extra: Any) -> Dict[str, Any]:
    if exc.retryable:
        return fail(
            "backend_unavailable",
            "The Flourish booking system is temporarily unavailable. Tell the user, and offer to try again "
            f"shortly. ({exc.message})",
            retryable=True,
            **extra,
        )
    return fail(exc.code, exc.message, retryable=False, details=exc.details, **extra)


def _verified_customers(ctx: ToolContext) -> Dict[str, dict]:
    return ctx.session.memory.setdefault("flourish_verified_customers", {})


async def _alternative_sessions(ctx: ToolContext, class_id: str, seats: int, around: datetime) -> List[dict]:
    today = ctx.clock.now().date()
    start = max(today, around.date() - timedelta(days=3))
    try:
        data = await _client(ctx).sessions(
            start.isoformat(), (start + timedelta(days=21)).isoformat(), class_id=class_id, only_bookable=True
        )
    except ApiError:
        return []
    return [s for s in data["sessions"] if s["seats_left"] >= seats][:6]


# --------------------------------------------------------------------------- read tools
async def get_available_classes(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    try:
        data = await _client(ctx).classes(args.get("category"))
    except ApiError as exc:
        return _api_fail(exc)
    classes = data["classes"]
    query = (args.get("name_query") or "").lower().strip()
    if query:
        matched = [c for c in classes if query in c["name"].lower() or query in c["category"]]
        if not matched:
            return ok(classes, note=f"No class matches '{args['name_query']}'; these are all classes offered.")
        classes = matched
        if len(classes) > 1:
            return ok(classes, note="Several classes match; ask the user which one they mean.")
    return ok(classes)


async def get_class_details(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    errors: List[str] = []
    class_id = require_str(args, "class_id", errors)
    if errors:
        return fail("invalid_arguments", " ".join(errors))
    try:
        data = await _client(ctx).class_details(class_id)
    except ApiError as exc:
        return _api_fail(exc)
    return ok(data["class"])


async def get_class_availability(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    errors: List[str] = []
    d_from = parse_date(args.get("date"), "date", errors)
    d_to = parse_date(args["date_to"], "date_to", errors) if args.get("date_to") else d_from
    if errors:
        return fail("invalid_arguments", " ".join(errors))
    today = ctx.clock.now().date()
    if d_to < today:
        return fail("date_in_past", f"{d_to.isoformat()} is in the past (today is {today.isoformat()}).")
    d_from = max(d_from, today)
    if d_from > today + timedelta(days=MAX_DAYS_AHEAD):
        return fail("outside_booking_window", f"Classes can be booked at most {MAX_DAYS_AHEAD} days ahead.")
    if (d_to - d_from).days > MAX_RANGE_DAYS:
        d_to = d_from + timedelta(days=MAX_RANGE_DAYS)
    try:
        data = await _client(ctx).sessions(
            d_from.isoformat(), d_to.isoformat(), class_id=args.get("class_id"), category=args.get("category")
        )
    except ApiError as exc:
        return _api_fail(exc)
    sessions = data["sessions"]
    min_seats = args.get("min_seats") or 1
    bookable = [s for s in sessions if s["bookable"] and s["seats_left"] >= min_seats]
    unavailable = [
        {"session_id": s["session_id"], "class_name": s["class_name"], "start": s["start"],
         "reason": "sold out" if s["seats_left"] == 0 else ("closed" if not s["bookable"] else f"only {s['seats_left']} left")}
        for s in sessions if s not in bookable
    ]
    result = {
        "date_from": data["date_from"],
        "date_to": data["date_to"],
        "total_bookable": len(bookable),
        "sessions": bookable[:MAX_SESSIONS_RETURNED],
        "unavailable_sessions": unavailable[:10],
    }
    if not bookable:
        return ok(result, note="No bookable sessions match. Offer other dates or classes.")
    return ok(result)


async def get_customer_details(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    errors: List[str] = []
    email = validate_email(args.get("email"), required=True, errors=errors)
    if errors:
        return fail("invalid_arguments", " ".join(errors))
    try:
        data = await _client(ctx).lookup_customer(email)
    except ApiError as exc:
        return _api_fail(exc)
    if not data.get("found"):
        return ok({"found": False}, note="No customer account. Collect full name (and optional phone) to create one.")
    customer = data["customer"]
    _verified_customers(ctx)[customer["id"]] = customer
    return ok({"found": True, "customer_id": customer["id"], "full_name": customer["full_name"]})


async def get_flourish_booking_status(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    errors: List[str] = []
    booking_id = require_str(args, "booking_id", errors)
    if errors:
        return fail("invalid_arguments", " ".join(errors))
    try:
        data = await _client(ctx).get_booking(booking_id)
    except ApiError as exc:
        return _api_fail(exc)
    return ok(data["booking"])


# --------------------------------------------------------------------------- prepare / commit
async def prepare_flourish_booking(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    errors: List[str] = []
    missing: List[str] = []
    session_id = args.get("session_id")
    seats = args.get("seats")
    if not session_id:
        missing.append("session_id")
    if seats is None:
        missing.append("seats")
    customer = None
    new_customer = None
    if args.get("customer_id"):
        customer = _verified_customers(ctx).get(args["customer_id"])
        if not customer:
            errors.append("customer_id must come from a successful get_customer_details lookup in this conversation.")
    elif args.get("new_customer"):
        c_errors, new_customer = validate_new_customer(args["new_customer"])
        errors.extend(c_errors)
    else:
        missing.append("customer (existing customer email lookup or new customer details)")
    if args.get("participants_meet_min_age") is None:
        missing.append("participants_meet_min_age (ask the user to confirm all participants meet the class minimum age)")
    if missing or errors:
        return fail(
            "missing_or_invalid_information",
            "Cannot prepare the booking yet.",
            missing_fields=missing,
            validation_errors=errors,
            instruction="Ask the user only for the missing/invalid items, then call this tool again.",
        )

    client = _client(ctx)
    class_id, _, stamp = session_id.rpartition("_")
    try:
        start = datetime.strptime(stamp, "%Y%m%d%H%M")
    except ValueError:
        return fail("unknown_session", f"'{session_id}' is not a valid session id. Use ids from get_class_availability.")
    try:
        cls = (await client.class_details(class_id))["class"]
        live = await client.sessions(start.date().isoformat(), class_id=class_id)
    except ApiError as exc:
        return _api_fail(exc)

    if args.get("participants_meet_min_age") is False:
        return fail("participant_age_not_eligible", f"{cls['name']} requires all participants to be at least {cls['min_age']}.")
    seat_errors = validate_seats(seats, cls["max_seats_per_booking"])
    window_errors = validate_session_start(start, ctx.clock.now())
    if seat_errors or window_errors:
        return fail("invalid_booking", " ".join(seat_errors + window_errors))

    session = next((s for s in live["sessions"] if s["session_id"] == session_id), None)
    if session is None:
        return fail("unknown_session", f"No session '{session_id}' exists.")
    if not session["bookable"] or session["seats_left"] < seats:
        return fail(
            "insufficient_seats",
            f"{cls['name']} on {session['start']} has {session['seats_left']} seat(s) left; {seats} requested.",
            seats_left=session["seats_left"],
            alternative_sessions=await _alternative_sessions(ctx, class_id, seats, start),
            instruction="Show these real alternatives (or fewer seats) and ask the user to choose.",
        )

    payload: Dict[str, Any] = {"session_id": session_id, "seats": seats, "notes": (args.get("notes") or "").strip() or None}
    if customer:
        payload["customer_id"] = customer["id"]
        who = f"{customer['full_name']} ({customer['email']})"
    else:
        payload["new_customer"] = new_customer
        who = f"{new_customer['full_name']} ({new_customer['email']}) - new customer"
    total = round(cls["price_per_seat"] * seats, 2)
    summary = {
        "business": "Flourish class booking",
        "class": cls["name"],
        "date": start.strftime("%A, %d %B %Y"),
        "time": f"{start.strftime('%I:%M %p')} ({cls['duration_minutes']} min)",
        "location": cls["location"],
        "seats": seats,
        "price": f"{seats} x {cls['price_per_seat']:.2f} = {total:.2f} {cls['currency']}",
        "customer": who,
    }
    pending = create_pending(ctx.session, ENV, payload, summary)
    return ok(
        {"pending_booking_id": pending.id, "summary": summary},
        instruction=(
            "Show this summary (including the total price) and ask the user to explicitly confirm. Do NOT "
            "call create_flourish_booking until the user replies with a clear yes."
        ),
    )


async def create_flourish_booking(args: Dict[str, Any], ctx: ToolContext) -> Dict[str, Any]:
    pending_id = str(args.get("pending_booking_id") or "")
    already = previously_committed(ctx.session, pending_id)
    if already:
        return ok(already, duplicate_request=True, note="This booking was already completed; no new booking was made.")
    blocked = commit_precheck(ctx.session, ENV, pending_id)
    if blocked:
        return blocked
    pending = ctx.session.pending
    try:
        data = await _client(ctx).create_booking(pending.payload, pending.idempotency_key)
    except ApiError as exc:
        if exc.code == "insufficient_seats":
            ctx.session.pending = None
            stamp = pending.payload["session_id"].rpartition("_")[2]
            alternatives = await _alternative_sessions(
                ctx, pending.payload["session_id"].rpartition("_")[0], pending.payload["seats"],
                datetime.strptime(stamp, "%Y%m%d%H%M"),
            )
            return fail(
                "insufficient_seats",
                f"Seats sold out before the booking completed ({exc.message}). Nothing was booked.",
                alternative_sessions=alternatives,
                instruction="Apologise, show these updated options and ask the user to choose again.",
            )
        if exc.code == "duplicate_booking":
            ctx.session.pending = None
        return _api_fail(exc, booked=False)
    booking = data["booking"]
    record_commit(ctx.session, {"business": "flourish", **booking})
    return ok(booking, idempotent_replay=data.get("idempotent_replay", False))


# --------------------------------------------------------------------------- registration
def flourish_tools() -> List[Tool]:
    return [
        Tool(
            "get_available_classes",
            "List Flourish classes (id, name, category, price per seat, duration, min age, max seats per "
            "booking, weekly schedule). Filter by category or name_query (e.g. 'cooking', 'pottery').",
            {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": ["cooking", "art", "wellness"]},
                    "name_query": {"type": "string"},
                },
            },
            get_available_classes,
            ENV,
        ),
        Tool(
            "get_class_details",
            "Get full details for one Flourish class by class_id.",
            {"type": "object", "properties": {"class_id": {"type": "string"}}, "required": ["class_id"]},
            get_class_details,
            ENV,
        ),
        Tool(
            "get_class_availability",
            "Get REAL upcoming class sessions with live seats_left for a date or date range (max 31 days). "
            "Filter by class_id or category; min_seats hides sessions without enough seats. Only offer "
            "sessions returned by this tool.",
            {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "YYYY-MM-DD (start of range)."},
                    "date_to": {"type": "string", "description": "Optional YYYY-MM-DD end of range."},
                    "class_id": {"type": "string"},
                    "category": {"type": "string", "enum": ["cooking", "art", "wellness"]},
                    "min_seats": {"type": "integer", "minimum": 1},
                },
                "required": ["date"],
            },
            get_class_availability,
            ENV,
        ),
        Tool(
            "get_customer_details",
            "Look up an existing Flourish customer by email. Returns customer_id if found.",
            {"type": "object", "properties": {"email": {"type": "string"}}, "required": ["email"]},
            get_customer_details,
            ENV,
        ),
        Tool(
            "prepare_flourish_booking",
            "Validate a chosen session, seat count and customer against live Flourish data and produce a "
            "booking summary with total price + pending_booking_id. Does NOT book. Provide customer_id (from "
            "get_customer_details) OR new_customer. Reports exactly which information is missing.",
            {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string"},
                    "seats": {"type": "integer", "minimum": 1},
                    "customer_id": {"type": "string"},
                    "new_customer": {
                        "type": "object",
                        "properties": {
                            "full_name": {"type": "string"},
                            "email": {"type": "string"},
                            "phone": {"type": "string", "description": "Optional."},
                        },
                        "required": ["full_name", "email"],
                    },
                    "participants_meet_min_age": {
                        "type": "boolean",
                        "description": "User confirmed every participant meets the class minimum age.",
                    },
                    "notes": {"type": "string", "description": "Optional, e.g. dietary needs."},
                },
            },
            prepare_flourish_booking,
            ENV,
        ),
        Tool(
            "create_flourish_booking",
            "Place the prepared Flourish booking/order. ONLY call after the user has seen the summary from "
            "prepare_flourish_booking and explicitly confirmed (e.g. 'yes') in their latest message.",
            {
                "type": "object",
                "properties": {"pending_booking_id": {"type": "string"}},
                "required": ["pending_booking_id"],
            },
            create_flourish_booking,
            ENV,
        ),
        Tool(
            "get_flourish_booking_status",
            "Get the current status/details of a Flourish booking by its id (e.g. FL-1A2B3C4D).",
            {"type": "object", "properties": {"booking_id": {"type": "string"}}, "required": ["booking_id"]},
            get_flourish_booking_status,
            ENV,
        ),
    ]
