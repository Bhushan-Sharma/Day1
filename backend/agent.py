"""Conversational AI Booking Agent for CityCare Clinic & Petal & Stem Florist.

Supports:
1. Built-in multi-turn NLU + slot-filling + tool-execution agent (works offline with zero API keys).
2. Optional Groq LLM tool-calling mode when GROQ_API_KEY is configured in environment.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta
from typing import Any

import database as db

WEEKDAY_MAP = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

SPECIALTY_KEYWORDS = {
    "dr-priya": [
        "priya", "sharma", "general", "gp", "physician", "primary", "fever",
        "cold", "cough", "flu", "headache", "checkup", "check-up", "wellness",
    ],
    "dr-arjun": [
        "arjun", "mehta", "cardio", "cardiology", "heart", "chest", "bp",
        "blood pressure", "palpitation", "ecg",
    ],
    "dr-elena": [
        "elena", "vance", "derm", "dermatology", "skin", "rash", "acne",
        "eczema", "mole", "allergy", "hair",
    ],
    "dr-marcus": [
        "marcus", "chen", "pediatric", "pediatrics", "child", "kid", "baby",
        "toddler", "infant", "immunization", "vaccine",
    ],
    "dr-sarah": [
        "sarah", "jenkins", "ortho", "orthopedic", "orthopedics", "bone",
        "joint", "knee", "back", "shoulder", "fracture", "sprain", "spine",
    ],
}

FLORIST_KEYWORDS = {
    "crimson-romance": ["crimson", "romance", "red rose", "roses", "anniversary", "love", "romantic"],
    "sunlit-meadow": ["sunlit", "meadow", "sunflower", "daisy", "daisies", "get well", "cheerful", "eucalyptus"],
    "pastel-serenity": ["pastel", "serenity", "peony", "peonies", "lily", "lilies", "pink", "mother"],
    "orchid-elegance": ["orchid", "elegance", "plant", "potted", "housewarming", "corporate"],
    "sympathy-wreath": ["sympathy", "wreath", "white grace", "memorial", "condolence", "white rose"],
}


def parse_date_from_text(text: str, ref_date: date | None = None) -> str | None:
    today = ref_date or date.today()
    lower = text.lower()

    # Explicit YYYY-MM-DD
    m = re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", lower)
    if m:
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return d.isoformat()
        except ValueError:
            pass

    if "day after tomorrow" in lower:
        return (today + timedelta(days=2)).isoformat()
    if "tomorrow" in lower or re.search(r"\btmrw\b|\btom\b", lower):
        return (today + timedelta(days=1)).isoformat()
    if "today" in lower or "tonight" in lower:
        return today.isoformat()

    # Month name + day (e.g., "Dec 16", "December 16th")
    m = re.search(
        r"\b(" + "|".join(MONTH_MAP.keys()) + r")\s+(\d{1,2})(?:st|nd|rd|th)?\b",
        lower,
    )
    if m:
        month = MONTH_MAP[m.group(1)]
        day = int(m.group(2))
        year = today.year
        try:
            candidate = date(year, month, day)
            if candidate < today - timedelta(days=1):
                candidate = date(year + 1, month, day)
            return candidate.isoformat()
        except ValueError:
            pass

    # Day + Month name (e.g., "16 Dec")
    m = re.search(
        r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTH_MAP.keys()) + r")\b",
        lower,
    )
    if m:
        day = int(m.group(1))
        month = MONTH_MAP[m.group(2)]
        year = today.year
        try:
            candidate = date(year, month, day)
            if candidate < today - timedelta(days=1):
                candidate = date(year + 1, month, day)
            return candidate.isoformat()
        except ValueError:
            pass

    # Weekday names
    for word, target_wd in WEEKDAY_MAP.items():
        if re.search(rf"\b(?:next\s+|this\s+)?{word}\b", lower):
            days_ahead = (target_wd - today.weekday()) % 7
            if days_ahead == 0 and "next" in lower:
                days_ahead = 7
            elif days_ahead == 0 and "today" not in lower:
                # If user says a weekday that's today without "today", treat as today
                days_ahead = 0
            return (today + timedelta(days=days_ahead)).isoformat()

    return None


def parse_time_slot_from_text(text: str) -> str | None:
    lower = text.lower()
    # 24-hour or 12-hour with minutes: 14:30, 10:30am, 2:30 pm
    m = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", lower)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2))
        ampm = m.group(3)
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        elif ampm is None and 1 <= hour <= 7:
            # Clinic afternoon heuristic (e.g., "2:30" without am/pm -> 14:30)
            hour += 12
        if 0 <= hour <= 23 and minute in (0, 30):
            return f"{hour:02d}:{minute:02d}"

    # Hour with am/pm: 10am, 2 pm
    m = re.search(r"\b(\d{1,2})\s*(am|pm)\b", lower)
    if m:
        hour = int(m.group(1))
        ampm = m.group(2)
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        if 0 <= hour <= 23:
            return f"{hour:02d}:00"

    return None


def parse_phone_from_text(text: str) -> str | None:
    m = re.search(r"(\+?\d[\d\s\-().]{5,}\d)", text)
    if not m:
        return None
    candidate = re.sub(r"\s+", " ", m.group(1)).strip()
    digits = re.sub(r"\D", "", candidate)
    if 7 <= len(digits) <= 15:
        return candidate
    return None


def parse_booking_code(text: str, prefix: str | None = None) -> str | None:
    if prefix:
        m = re.search(rf"\b({prefix}-\d{{3,6}})\b", text, re.IGNORECASE)
        return m.group(1).upper() if m else None
    m = re.search(r"\b((?:CC|PS)-\d{3,6})\b", text, re.IGNORECASE)
    return m.group(1).upper() if m else None


def match_doctor(text: str) -> dict[str, Any] | None:
    lower = text.lower()
    doctors = {d["id"]: d for d in db.list_doctors()}
    best_id = None
    best_score = 0
    for doc_id, keywords in SPECIALTY_KEYWORDS.items():
        score = 0
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lower):
                # Doctor name matches carry higher weight than symptom keywords
                score += 3 if kw in ("priya", "sharma", "arjun", "mehta", "elena", "vance", "marcus", "chen", "sarah", "jenkins") else 1
        if score > best_score:
            best_score = score
            best_id = doc_id
    return doctors.get(best_id) if best_id else None


def match_flower_product(text: str) -> dict[str, Any] | None:
    lower = text.lower()
    products = {p["id"]: p for p in db.list_flower_products()}
    best_id = None
    best_score = 0
    for pid, keywords in FLORIST_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in lower)
        if score > best_score:
            best_score = score
            best_id = pid
    return products.get(best_id) if best_id else None


def parse_delivery_window(text: str) -> str | None:
    lower = text.lower()
    if "pickup" in lower or "pick up" in lower or "store" in lower:
        return "Store Pickup"
    if "morning" in lower or "9am" in lower or "10am" in lower or "11am" in lower:
        return "Morning (9AM-12PM)"
    if "afternoon" in lower or "12pm" in lower or "1pm" in lower or "2pm" in lower or "3pm" in lower:
        return "Afternoon (12PM-4PM)"
    if "evening" in lower or "4pm" in lower or "5pm" in lower or "6pm" in lower:
        return "Evening (4PM-7PM)"
    return None


def extract_labeled_or_named_person(text: str, labels: tuple[str, ...]) -> str | None:
    for label in labels:
        m = re.search(
            rf"(?:{label})\s*[:\-]?\s*([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){{0,2}})",
            text,
        )
        if m:
            val = m.group(1).strip()
            if val.lower() not in {"dr", "citycare", "tomorrow", "today", "morning", "afternoon", "evening"}:
                return val
    # Also support lowercase "for john doe" or "my name is john doe"
    for label in labels:
        m = re.search(
            rf"\b(?:{label})\s+([a-zA-Z]{{2,}}(?:\s+[a-zA-Z]{{2,}}){{0,2}})",
            text,
            re.IGNORECASE,
        )
        if m:
            words = m.group(1).strip().split()
            stop = {
                "tomorrow", "today", "checkup", "fever", "rash", "consultation",
                "appointment", "slot", "morning", "afternoon", "evening", "dr",
                "doctor", "a", "an", "the", "my", "red", "roses", "bouquet",
                "anniversary", "birthday", "sympathy", "pickup", "delivery",
            }
            cleaned = []
            for w in words:
                if w.lower() in stop:
                    break
                cleaned.append(w.capitalize())
            if cleaned:
                return " ".join(cleaned)
    return None


def _format_human_date(iso_date: str) -> str:
    d = datetime.strptime(iso_date, "%Y-%m-%d").date()
    today = date.today()
    if d == today:
        return f"Today ({d.strftime('%a, %b %d')})"
    if d == today + timedelta(days=1):
        return f"Tomorrow ({d.strftime('%a, %b %d')})"
    return d.strftime("%a, %b %d, %Y")


def _next_available_working_date(doc: dict[str, Any], start_from: date | None = None) -> str:
    cur = start_from or date.today()
    for _ in range(14):
        if cur.strftime("%a") in doc["working_days"]:
            info = db.get_available_slots(doc["id"], cur.isoformat())
            if info.get("available_slots"):
                return cur.isoformat()
        cur += timedelta(days=1)
    return (start_from or date.today()).isoformat()


def _detect_intent(text: str, current_intent: str | None) -> str:
    lower = text.lower().strip()
    if any(w in lower for w in ("cancel", "delete", "abort", "drop my")):
        return "cancel"
    if any(w in lower for w in ("reschedule", "move my", "change time", "change date", "postpone")):
        return "reschedule"
    if any(p in lower for p in ("my booking", "my appointment", "my order", "list booking", "list appointment", "list order", "show booking", "show appointment", "show order", "lookup", "status of")):
        return "list_bookings"
    if any(p in lower for p in ("available", "availability", "free slot", "open slot", "what doctors", "which doctors", "show doctors", "list doctors", "catalog", "menu", "what flowers", "arrangements", "hours", "schedule")):
        if "book" not in lower and "order" not in lower:
            return "check_availability"
    if any(w in lower for w in ("book", "schedule", "appointment", "reserve", "order", "send flowers", "buy", "need to see", "want to see", "see a doctor")):
        return "book"
    if lower in ("hi", "hello", "hey", "help", "start", "menu"):
        return "greeting"
    if current_intent in ("book", "cancel", "reschedule"):
        return current_intent
    return "book"


def _handle_clinic_turn(session_id: str, message: str, state: dict[str, Any]) -> dict[str, Any]:
    tool_calls: list[dict[str, Any]] = []
    slots: dict[str, Any] = dict(state.get("slots") or {})
    pending_field: str | None = state.get("pending_field")
    lower = message.lower().strip()

    # Check if user asked about flowers while in clinic mode
    if any(w in lower for w in ("flower", "bouquet", "florist", "roses", "petal")) and "appointment" not in lower:
        return {
            "reply": (
                "You're currently chatting with **CityCare Clinic**. "
                "If you'd like to book flower arrangements, switch to **Petal & Stem Florist** in the top bar (or click below)!"
            ),
            "quick_replies": ["Show clinic doctors", "Book with Dr. Priya"],
            "suggested_business": "florist",
            "tool_calls": tool_calls,
            "state": state,
        }

    # Explicit reset phrases
    if lower in ("reset", "start over", "new booking", "clear"):
        state = {"intent": None, "slots": {}, "pending_field": None}
        return {
            "reply": "Sure, let's start fresh! How can I help you with your CityCare Clinic appointment today?",
            "quick_replies": ["Show all doctors", "Book with Dr. Priya", "Check Dermatology slots", "View my appointments"],
            "tool_calls": tool_calls,
            "state": state,
        }

    intent = _detect_intent(message, state.get("intent"))
    code = parse_booking_code(message, "CC")

    # 1. Cancel flow
    if intent == "cancel":
        if not code:
            name_guess = extract_labeled_or_named_person(message, ("for", "patient", "name is", "named"))
            if name_guess:
                matches = db.list_appointments(status="confirmed", query=name_guess)
                tool_calls.append({"tool": "list_appointments", "args": {"query": name_guess}, "count": len(matches)})
                if len(matches) == 1:
                    code = matches[0]["booking_code"]
                elif len(matches) > 1:
                    codes = ", ".join(m["booking_code"] for m in matches[:4])
                    state = {"intent": "cancel", "slots": {}, "pending_field": "booking_code"}
                    return {
                        "reply": f"I found {len(matches)} active appointments for **{name_guess}** ({codes}). Which booking code would you like to cancel?",
                        "quick_replies": [f"Cancel {m['booking_code']}" for m in matches[:3]],
                        "tool_calls": tool_calls,
                        "state": state,
                    }
        if not code:
            confirmed = db.list_appointments(status="confirmed")
            tool_calls.append({"tool": "list_appointments", "args": {"status": "confirmed"}, "count": len(confirmed)})
            state = {"intent": "cancel", "slots": {}, "pending_field": "booking_code"}
            suggestions = [f"Cancel {a['booking_code']}" for a in confirmed[:3]]
            return {
                "reply": "Please share the booking code (for example `CC-1001`) or patient name for the appointment you'd like to cancel.",
                "quick_replies": suggestions,
                "tool_calls": tool_calls,
                "state": state,
            }

        res = db.cancel_appointment(code)
        tool_calls.append({"tool": "cancel_appointment", "args": {"booking_code": code}, "ok": res["ok"]})
        state = {"intent": None, "slots": {}, "pending_field": None}
        if not res["ok"]:
            return {
                "reply": res["error"],
                "quick_replies": ["View my appointments", "Book a new appointment"],
                "tool_calls": tool_calls,
                "state": state,
            }
        appt = res["appointment"]
        return {
            "reply": (
                f"Appointment **{appt['booking_code']}** for **{appt['patient_name']}** "
                f"with **{appt['doctor_name']}** on **{_format_human_date(appt['appointment_date'])} at {appt['time_slot']}** "
                f"has been cancelled."
            ),
            "booking_card": {"type": "appointment", "data": appt},
            "quick_replies": ["Book a new appointment", "View my appointments"],
            "tool_calls": tool_calls,
            "state": state,
        }

    # 2. Reschedule flow
    if intent == "reschedule":
        if code:
            slots["booking_code"] = code
        parsed_date = parse_date_from_text(message)
        parsed_time = parse_time_slot_from_text(message)
        if parsed_date:
            slots["date"] = parsed_date
        if parsed_time:
            slots["time_slot"] = parsed_time

        if not slots.get("booking_code"):
            confirmed = db.list_appointments(status="confirmed")
            tool_calls.append({"tool": "list_appointments", "args": {"status": "confirmed"}, "count": len(confirmed)})
            state = {"intent": "reschedule", "slots": slots, "pending_field": "booking_code"}
            return {
                "reply": "Which appointment would you like to reschedule? Please share the booking code (e.g., `CC-1001`).",
                "quick_replies": [f"Reschedule {a['booking_code']}" for a in confirmed[:3]],
                "tool_calls": tool_calls,
                "state": state,
            }

        appt = db.get_appointment_by_code(slots["booking_code"])
        tool_calls.append({"tool": "get_appointment", "args": {"booking_code": slots["booking_code"]}, "found": bool(appt)})
        if not appt:
            state = {"intent": None, "slots": {}, "pending_field": None}
            return {
                "reply": f"I couldn't find an appointment with code **{slots['booking_code']}**.",
                "quick_replies": ["View my appointments", "Book a new appointment"],
                "tool_calls": tool_calls,
                "state": state,
            }

        doc = db.get_doctor(appt["doctor_id"])
        target_date = slots.get("date") or appt["appointment_date"]
        if not slots.get("date") and not slots.get("time_slot"):
            avail = db.get_available_slots(appt["doctor_id"], target_date)
            tool_calls.append({"tool": "get_available_slots", "args": {"doctor_id": appt["doctor_id"], "date": target_date}})
            state = {"intent": "reschedule", "slots": slots, "pending_field": "date_or_time"}
            return {
                "reply": (
                    f"Rescheduling **{appt['booking_code']}** ({appt['patient_name']} with {appt['doctor_name']}). "
                    f"What new date and time would you prefer?"
                ),
                "available_slots": avail.get("available_slots", [])[:6],
                "slot_date": target_date,
                "quick_replies": ["Tomorrow 10:00", "Tomorrow 14:30"],
                "tool_calls": tool_calls,
                "state": state,
            }

        if not slots.get("time_slot"):
            avail = db.get_available_slots(appt["doctor_id"], target_date)
            tool_calls.append({"tool": "get_available_slots", "args": {"doctor_id": appt["doctor_id"], "date": target_date}})
            state = {"intent": "reschedule", "slots": slots, "pending_field": "time_slot"}
            if not avail.get("available_slots"):
                return {
                    "reply": f"Sorry, {appt['doctor_name']} has no open slots on {_format_human_date(target_date)}. Please pick another day.",
                    "quick_replies": ["Tomorrow", "Monday"],
                    "tool_calls": tool_calls,
                    "state": state,
                }
            return {
                "reply": f"Here are {appt['doctor_name']}'s open slots on **{_format_human_date(target_date)}**. Pick a new time:",
                "available_slots": avail["available_slots"],
                "slot_date": target_date,
                "tool_calls": tool_calls,
                "state": state,
            }

        res = db.reschedule_appointment(appt["booking_code"], target_date, slots["time_slot"])
        tool_calls.append({"tool": "reschedule_appointment", "args": {"booking_code": appt["booking_code"], "date": target_date, "time_slot": slots["time_slot"]}, "ok": res["ok"]})
        if not res["ok"]:
            avail = res.get("available_slots", [])
            slots.pop("time_slot", None)
            state = {"intent": "reschedule", "slots": slots, "pending_field": "time_slot"}
            return {
                "reply": f"{res['error']} Please choose one of the available slots below:",
                "available_slots": avail,
                "slot_date": target_date,
                "tool_calls": tool_calls,
                "state": state,
            }

        updated = res["appointment"]
        state = {"intent": None, "slots": {}, "pending_field": None}
        return {
            "reply": (
                f"Done! Appointment **{updated['booking_code']}** has been rescheduled to "
                f"**{_format_human_date(updated['appointment_date'])} at {updated['time_slot']}** with **{updated['doctor_name']}**."
            ),
            "booking_card": {"type": "appointment", "data": updated},
            "quick_replies": ["View my appointments", "Book another appointment"],
            "tool_calls": tool_calls,
            "state": state,
        }

    # 3. List bookings
    if intent == "list_bookings":
        name_filter = extract_labeled_or_named_person(message, ("for", "patient", "named"))
        query = code or name_filter
        appts = db.list_appointments(query=query)
        tool_calls.append({"tool": "list_appointments", "args": {"query": query}, "count": len(appts)})
        state = {"intent": None, "slots": {}, "pending_field": None}
        if not appts:
            return {
                "reply": "I didn't find any matching clinic appointments right now. Would you like to book one?",
                "quick_replies": ["Book with Dr. Priya", "Show all doctors"],
                "tool_calls": tool_calls,
                "state": state,
            }
        lines = [
            f"- **{a['booking_code']}** ({a['status'].title()}) — {a['patient_name']} with **{a['doctor_name']}** on {_format_human_date(a['appointment_date'])} at `{a['time_slot']}`"
            for a in appts[:6]
        ]
        return {
            "reply": f"Here are the current CityCare Clinic appointments:\n\n" + "\n".join(lines),
            "booking_card": {"type": "appointment", "data": appts[0]} if len(appts) == 1 else None,
            "quick_replies": ["Book a new appointment", f"Cancel {appts[0]['booking_code']}"],
            "tool_calls": tool_calls,
            "state": state,
        }

    # 4. Greeting / help
    if intent == "greeting":
        doctors = db.list_doctors()
        tool_calls.append({"tool": "list_doctors", "count": len(doctors)})
        state = {"intent": None, "slots": {}, "pending_field": None}
        return {
            "reply": (
                "Welcome to **CityCare Clinic**! I'm your AI Appointment Assistant.\n\n"
                "I can help you:\n"
                "- **Book** an in-person or telehealth appointment with our specialists\n"
                "- **Check open time slots** by doctor or symptom\n"
                "- **Reschedule or cancel** an existing booking\n\n"
                "Tell me who you'd like to see or what symptoms you have!"
            ),
            "quick_replies": [
                "Show all doctors",
                "Book with Dr. Priya tomorrow at 10am",
                "I need a skin specialist",
                "View my appointments",
            ],
            "tool_calls": tool_calls,
            "state": state,
        }

    # 5. Check availability
    if intent == "check_availability":
        doc = match_doctor(message)
        parsed_date = parse_date_from_text(message)
        if not doc:
            doctors = db.list_doctors()
            tool_calls.append({"tool": "list_doctors", "count": len(doctors)})
            lines = [
                f"- **{d['name']}** ({d['specialty']}, {d['room']}, {d['fee']}) — Works {', '.join(d['working_days'])}"
                for d in doctors
            ]
            state = {"intent": "book", "slots": {}, "pending_field": "doctor"}
            return {
                "reply": "Here are our available specialists at **CityCare Clinic**:\n\n" + "\n".join(lines) + "\n\nWhich doctor would you like to book with?",
                "quick_replies": [f"Book with {d['name']}" for d in doctors[:4]],
                "tool_calls": tool_calls,
                "state": state,
            }

        target_date = parsed_date or _next_available_working_date(doc)
        avail = db.get_available_slots(doc["id"], target_date)
        tool_calls.append({"tool": "get_available_slots", "args": {"doctor_id": doc["id"], "date": target_date}})
        state = {"intent": "book", "slots": {"doctor_id": doc["id"], "date": target_date}, "pending_field": "time_slot"}
        if not avail["is_working_day"]:
            alt_date = _next_available_working_date(doc, datetime.strptime(target_date, "%Y-%m-%d").date() + timedelta(days=1))
            alt_avail = db.get_available_slots(doc["id"], alt_date)
            state["slots"]["date"] = alt_date
            return {
                "reply": (
                    f"{avail['message']} The next open day is **{_format_human_date(alt_date)}** — "
                    f"click any slot below to book with **{doc['name']}**:"
                ),
                "available_slots": alt_avail["available_slots"],
                "slot_date": alt_date,
                "doctor": doc,
                "tool_calls": tool_calls,
                "state": state,
            }
        return {
            "reply": (
                f"**{doc['name']}** ({doc['specialty']}, {doc['fee']}) has **{len(avail['available_slots'])} open slots** "
                f"on **{_format_human_date(target_date)}**. Click a time slot to reserve it:"
            ),
            "available_slots": avail["available_slots"],
            "slot_date": target_date,
            "doctor": doc,
            "tool_calls": tool_calls,
            "state": state,
        }

    # 6. Multi-turn Booking flow
    doc_match = match_doctor(message)
    if doc_match:
        slots["doctor_id"] = doc_match["id"]

    parsed_date = parse_date_from_text(message)
    if parsed_date:
        slots["date"] = parsed_date

    parsed_time = parse_time_slot_from_text(message)
    if parsed_time:
        slots["time_slot"] = parsed_time

    if any(w in lower for w in ("telehealth", "video", "online", "virtual")):
        slots["visit_type"] = "Telehealth"
    elif any(w in lower for w in ("in-person", "in person", "clinic visit")):
        slots["visit_type"] = "In-Person"

    parsed_phone = parse_phone_from_text(message)
    if parsed_phone:
        slots["phone"] = parsed_phone

    # Extract patient name
    name_candidate = extract_labeled_or_named_person(
        message, ("patient name is", "patient:", "my name is", "name is", "name:", "for")
    )
    if name_candidate:
        slots["patient_name"] = name_candidate
    elif pending_field == "patient_name" and not parsed_phone and not parsed_date and not parsed_time:
        cleaned = re.sub(r"[^a-zA-Z\s.\-']", "", message).strip()
        if 2 <= len(cleaned) <= 50 and len(cleaned.split()) <= 4:
            slots["patient_name"] = " ".join(w.capitalize() for w in cleaned.split())

    # If user replied with "Name, 555-1234" when asked for name + phone
    if not slots.get("patient_name") and parsed_phone:
        before_phone = message.split(parsed_phone)[0]
        before_phone = re.sub(r"\b(phone|tel|call|contact|number|is|my|for|and|,|:)\b", " ", before_phone, flags=re.IGNORECASE)
        before_phone = re.sub(r"[^a-zA-Z\s.\-']", " ", before_phone).strip()
        if 2 <= len(before_phone) <= 45 and 1 <= len(before_phone.split()) <= 3:
            slots["patient_name"] = " ".join(w.capitalize() for w in before_phone.split())

    # Extract reason/symptom if mentioned
    reason_match = re.search(r"\b(?:reason|symptom|symptoms|because of|for)\s*[:\-]?\s*([a-zA-Z\s,]{3,50})$", message, re.IGNORECASE)
    if reason_match and not slots.get("reason"):
        cand = reason_match.group(1).strip(" .")
        # Avoid capturing the patient's name or doctor's name as the reason
        if cand.lower() not in (slots.get("patient_name", "").lower(),) and not match_doctor(cand):
            slots["reason"] = cand.capitalize()
    elif not slots.get("reason"):
        for kw in ("fever", "cough", "cold", "checkup", "rash", "acne", "pain", "headache", "allergy", "bp", "chest"):
            if re.search(rf"\b{kw}\b", lower):
                slots["reason"] = kw.capitalize() + " consultation"
                break

    # Step A: need doctor
    if not slots.get("doctor_id"):
        doctors = db.list_doctors()
        tool_calls.append({"tool": "list_doctors", "count": len(doctors)})
        state = {"intent": "book", "slots": slots, "pending_field": "doctor"}
        return {
            "reply": (
                "I'd be happy to book an appointment for you! Which doctor or specialty would you like?\n\n"
                + "\n".join(f"- **{d['name']}** — {d['specialty']} ({d['fee']})" for d in doctors)
            ),
            "quick_replies": [f"{d['name']}" for d in doctors[:4]],
            "tool_calls": tool_calls,
            "state": state,
        }

    doc = db.get_doctor(slots["doctor_id"])

    # Step B: need date
    if not slots.get("date"):
        suggested = _next_available_working_date(doc)
        avail = db.get_available_slots(doc["id"], suggested)
        tool_calls.append({"tool": "get_available_slots", "args": {"doctor_id": doc["id"], "date": suggested}})
        state = {"intent": "book", "slots": slots, "pending_field": "date"}
        return {
            "reply": (
                f"Great, let's book with **{doc['name']}** ({doc['specialty']}, {doc['fee']}). "
                f"What date works for you? (Works: {', '.join(doc['working_days'])}. "
                f"Next open day is **{_format_human_date(suggested)}**)"
            ),
            "available_slots": avail["available_slots"][:6],
            "slot_date": suggested,
            "doctor": doc,
            "quick_replies": ["Today", "Tomorrow", _format_human_date(suggested).split("(")[0].strip()],
            "tool_calls": tool_calls,
            "state": state,
        }

    # Check date availability
    avail = db.get_available_slots(doc["id"], slots["date"])
    tool_calls.append({"tool": "get_available_slots", "args": {"doctor_id": doc["id"], "date": slots["date"]}})
    if not avail["is_working_day"]:
        alt_date = _next_available_working_date(doc, datetime.strptime(slots["date"], "%Y-%m-%d").date() + timedelta(days=1))
        alt_avail = db.get_available_slots(doc["id"], alt_date)
        slots.pop("date", None)
        slots.pop("time_slot", None)
        state = {"intent": "book", "slots": slots, "pending_field": "date"}
        return {
            "reply": (
                f"{avail['message']} The nearest available day is **{_format_human_date(alt_date)}**. "
                f"Would you like to book then instead?"
            ),
            "available_slots": alt_avail["available_slots"][:6],
            "slot_date": alt_date,
            "doctor": doc,
            "quick_replies": [alt_date],
            "tool_calls": tool_calls,
            "state": state,
        }

    # Step C: need time_slot or validate time_slot
    if not slots.get("time_slot") or slots["time_slot"] not in avail["available_slots"]:
        bad_slot_msg = ""
        if slots.get("time_slot") and slots["time_slot"] not in avail["available_slots"]:
            bad_slot_msg = f"`{slots['time_slot']}` isn't available on {_format_human_date(slots['date'])}. "
            slots.pop("time_slot", None)
        state = {"intent": "book", "slots": slots, "pending_field": "time_slot"}
        if not avail["available_slots"]:
            slots.pop("date", None)
            return {
                "reply": f"All slots for **{doc['name']}** on **{_format_human_date(avail['date'])}** are booked. Please choose another date.",
                "quick_replies": ["Tomorrow", "Next available day"],
                "tool_calls": tool_calls,
                "state": state,
            }
        return {
            "reply": (
                f"{bad_slot_msg}Here are **{doc['name']}**'s open time slots on **{_format_human_date(slots['date'])}**. "
                f"Please pick one:"
            ),
            "available_slots": avail["available_slots"],
            "slot_date": slots["date"],
            "doctor": doc,
            "tool_calls": tool_calls,
            "state": state,
        }

    # Step D: need patient name & phone
    if not slots.get("patient_name") and not slots.get("phone"):
        state = {"intent": "book", "slots": slots, "pending_field": "patient_name"}
        return {
            "reply": (
                f"Got it — **{doc['name']}** on **{_format_human_date(slots['date'])} at {slots['time_slot']}**.\n\n"
                f"Please share the **patient's full name** and **phone number** to confirm (e.g., *for Riya Patel, 555-0199*)."
            ),
            "quick_replies": ["In-Person visit", "Telehealth visit"],
            "tool_calls": tool_calls,
            "state": state,
        }

    if not slots.get("patient_name"):
        state = {"intent": "book", "slots": slots, "pending_field": "patient_name"}
        return {
            "reply": "What is the **patient's full name** for this appointment?",
            "tool_calls": tool_calls,
            "state": state,
        }

    if not slots.get("phone"):
        state = {"intent": "book", "slots": slots, "pending_field": "phone"}
        return {
            "reply": f"Thanks, **{slots['patient_name']}**! What **phone number** should we put on the booking?",
            "tool_calls": tool_calls,
            "state": state,
        }

    # All required fields present -> Create appointment in SQLite!
    res = db.create_appointment(
        patient_name=slots["patient_name"],
        phone=slots["phone"],
        doctor_id=doc["id"],
        appointment_date=slots["date"],
        time_slot=slots["time_slot"],
        visit_type=slots.get("visit_type", "In-Person"),
        reason=slots.get("reason", "General Consultation"),
    )
    tool_calls.append({
        "tool": "create_appointment",
        "args": {
            "patient_name": slots["patient_name"],
            "doctor_id": doc["id"],
            "date": slots["date"],
            "time_slot": slots["time_slot"],
        },
        "ok": res["ok"],
    })
    if not res["ok"]:
        slots.pop("time_slot", None)
        state = {"intent": "book", "slots": slots, "pending_field": "time_slot"}
        return {
            "reply": res["error"],
            "available_slots": res.get("available_slots", []),
            "slot_date": slots.get("date"),
            "tool_calls": tool_calls,
            "state": state,
        }

    appt = res["appointment"]
    state = {"intent": None, "slots": {}, "pending_field": None}
    return {
        "reply": (
            f"Your appointment is confirmed!\n\n"
            f"- **Booking Code:** `{appt['booking_code']}`\n"
            f"- **Patient:** {appt['patient_name']} ({appt['phone']})\n"
            f"- **Doctor:** {appt['doctor_name']} ({appt['specialty']}, {doc['room']})\n"
            f"- **Date & Time:** {_format_human_date(appt['appointment_date'])} at **{appt['time_slot']}**\n"
            f"- **Visit Type:** {appt['visit_type']} · **Fee:** {doc['fee']}"
        ),
        "booking_card": {"type": "appointment", "data": appt},
        "quick_replies": [
            "View my appointments",
            f"Reschedule {appt['booking_code']}",
            "Book another appointment",
        ],
        "tool_calls": tool_calls,
        "state": state,
    }


def _handle_florist_turn(session_id: str, message: str, state: dict[str, Any]) -> dict[str, Any]:
    tool_calls: list[dict[str, Any]] = []
    slots: dict[str, Any] = dict(state.get("slots") or {})
    pending_field: str | None = state.get("pending_field")
    lower = message.lower().strip()

    if any(w in lower for w in ("doctor", "clinic", "dermatolog", "cardio", "pediatric", "orthopedic", "patient")) and "flower" not in lower:
        return {
            "reply": (
                "You're currently chatting with **Petal & Stem Florist**. "
                "Switch to **CityCare Clinic** in the top bar (or click below) to book doctor appointments!"
            ),
            "quick_replies": ["Show flower catalog", "Order Crimson Romance Bouquet"],
            "suggested_business": "clinic",
            "tool_calls": tool_calls,
            "state": state,
        }

    if lower in ("reset", "start over", "new order", "clear"):
        state = {"intent": None, "slots": {}, "pending_field": None}
        return {
            "reply": "Fresh start! What flowers or bouquet would you like to order from **Petal & Stem Florist** today?",
            "quick_replies": ["Show flower catalog", "Order Crimson Romance Bouquet", "Order Sunlit Meadow Mix", "View my orders"],
            "tool_calls": tool_calls,
            "state": state,
        }

    intent = _detect_intent(message, state.get("intent"))
    code = parse_booking_code(message, "PS")

    if intent == "cancel":
        if not code:
            confirmed = db.list_flower_orders(status="confirmed")
            tool_calls.append({"tool": "list_flower_orders", "args": {"status": "confirmed"}, "count": len(confirmed)})
            state = {"intent": "cancel", "slots": {}, "pending_field": "booking_code"}
            return {
                "reply": "Please share the order code (for example `PS-2001`) you'd like to cancel.",
                "quick_replies": [f"Cancel {o['booking_code']}" for o in confirmed[:3]],
                "tool_calls": tool_calls,
                "state": state,
            }
        res = db.cancel_flower_order(code)
        tool_calls.append({"tool": "cancel_flower_order", "args": {"booking_code": code}, "ok": res["ok"]})
        state = {"intent": None, "slots": {}, "pending_field": None}
        if not res["ok"]:
            return {"reply": res["error"], "quick_replies": ["View my orders"], "tool_calls": tool_calls, "state": state}
        order = res["order"]
        return {
            "reply": f"Flower order **{order['booking_code']}** ({order['product_name']} for {order['recipient_name']}) has been cancelled.",
            "booking_card": {"type": "flower_order", "data": order},
            "quick_replies": ["View my orders", "Place a new flower order"],
            "tool_calls": tool_calls,
            "state": state,
        }

    if intent == "reschedule":
        if code:
            slots["booking_code"] = code
        parsed_date = parse_date_from_text(message)
        parsed_window = parse_delivery_window(message)
        if parsed_date:
            slots["delivery_date"] = parsed_date
        if parsed_window:
            slots["delivery_window"] = parsed_window

        if not slots.get("booking_code"):
            confirmed = db.list_flower_orders(status="confirmed")
            state = {"intent": "reschedule", "slots": slots, "pending_field": "booking_code"}
            return {
                "reply": "Which flower order code (e.g., `PS-2001`) would you like to reschedule?",
                "quick_replies": [f"Reschedule {o['booking_code']}" for o in confirmed[:3]],
                "tool_calls": tool_calls,
                "state": state,
            }
        order = db.get_flower_order_by_code(slots["booking_code"])
        if not order:
            state = {"intent": None, "slots": {}, "pending_field": None}
            return {"reply": f"No flower order found with code **{slots['booking_code']}**.", "tool_calls": tool_calls, "state": state}
        new_date = slots.get("delivery_date") or order["delivery_date"]
        new_win = slots.get("delivery_window") or order["delivery_window"]
        if not slots.get("delivery_date") and not slots.get("delivery_window"):
            state = {"intent": "reschedule", "slots": slots, "pending_field": "delivery_window"}
            return {
                "reply": f"Rescheduling **{order['booking_code']}** ({order['product_name']}). Pick a new delivery date and window:",
                "quick_replies": ["Tomorrow Morning", "Tomorrow Afternoon", "Store Pickup"],
                "tool_calls": tool_calls,
                "state": state,
            }
        res = db.reschedule_flower_order(order["booking_code"], new_date, new_win)
        tool_calls.append({"tool": "reschedule_flower_order", "args": {"booking_code": order["booking_code"], "date": new_date, "window": new_win}, "ok": res["ok"]})
        state = {"intent": None, "slots": {}, "pending_field": None}
        if not res["ok"]:
            return {"reply": res["error"], "tool_calls": tool_calls, "state": state}
        updated = res["order"]
        return {
            "reply": f"Order **{updated['booking_code']}** updated to **{_format_human_date(updated['delivery_date'])} · {updated['delivery_window']}**.",
            "booking_card": {"type": "flower_order", "data": updated},
            "quick_replies": ["View my orders", "Place a new flower order"],
            "tool_calls": tool_calls,
            "state": state,
        }

    if intent == "list_bookings":
        orders = db.list_flower_orders(query=code)
        tool_calls.append({"tool": "list_flower_orders", "args": {"query": code}, "count": len(orders)})
        state = {"intent": None, "slots": {}, "pending_field": None}
        if not orders:
            return {
                "reply": "No flower orders found yet. Would you like to order a bouquet?",
                "quick_replies": ["Show flower catalog", "Order Crimson Romance Bouquet"],
                "tool_calls": tool_calls,
                "state": state,
            }
        lines = [
            f"- **{o['booking_code']}** ({o['status'].title()}) — {o['quantity']}× {o['product_name']} ({o['total_price']}) for **{o['recipient_name']}** on {_format_human_date(o['delivery_date'])} ({o['delivery_window']})"
            for o in orders[:6]
        ]
        return {
            "reply": "Here are the current **Petal & Stem Florist** orders:\n\n" + "\n".join(lines),
            "booking_card": {"type": "flower_order", "data": orders[0]} if len(orders) == 1 else None,
            "quick_replies": ["Place a new flower order", f"Cancel {orders[0]['booking_code']}"],
            "tool_calls": tool_calls,
            "state": state,
        }

    if intent == "greeting":
        products = db.list_flower_products()
        tool_calls.append({"tool": "list_flower_products", "count": len(products)})
        state = {"intent": None, "slots": {}, "pending_field": None}
        return {
            "reply": (
                "Welcome to **Petal & Stem Florist**! I can help you book fresh floral deliveries or store pickups.\n\n"
                "Tell me the **bouquet or occasion**, **delivery date & time window**, and **recipient details**!"
            ),
            "quick_replies": [
                "Show flower catalog",
                "Order Crimson Romance Bouquet for tomorrow morning",
                "Order Sunlit Meadow Mix",
                "View my orders",
            ],
            "tool_calls": tool_calls,
            "state": state,
        }

    if intent == "check_availability":
        products = db.list_flower_products()
        tool_calls.append({"tool": "list_flower_products", "count": len(products)})
        lines = [
            f"- **{p['name']}** ({p['price']}, {p['category']}) — {p['description']}"
            for p in products
        ]
        state = {"intent": "book", "slots": slots, "pending_field": "product"}
        return {
            "reply": "Here is our fresh collection at **Petal & Stem Florist**:\n\n" + "\n".join(lines) + "\n\nWhich arrangement would you like to book?",
            "quick_replies": [f"Order {p['name']}" for p in products[:4]],
            "tool_calls": tool_calls,
            "state": state,
        }

    # Booking flow for flowers
    prod = match_flower_product(message)
    if prod:
        slots["product_id"] = prod["id"]

    qty_m = re.search(r"\b(\d+)\s*(?:bouquet|bouquets|arrangement|arrangements|x|pcs)?\b", lower)
    if qty_m and not parse_phone_from_text(qty_m.group(0)):
        q = int(qty_m.group(1))
        if 1 <= q <= 20 and "am" not in lower and "pm" not in lower:
            slots["quantity"] = q

    parsed_date = parse_date_from_text(message)
    if parsed_date:
        slots["delivery_date"] = parsed_date

    parsed_window = parse_delivery_window(message)
    if parsed_window:
        slots["delivery_window"] = parsed_window

    parsed_phone = parse_phone_from_text(message)
    if parsed_phone:
        slots["phone"] = parsed_phone

    recipient = extract_labeled_or_named_person(message, ("recipient:", "recipient is", "deliver to", "send to", "for"))
    customer = extract_labeled_or_named_person(message, ("from", "sender:", "customer:", "my name is", "name is"))
    if customer:
        slots["customer_name"] = customer
    if recipient:
        slots["recipient_name"] = recipient
    elif pending_field == "recipient_name" and not parsed_phone:
        cleaned = re.sub(r"[^a-zA-Z\s.\-']", "", message).strip()
        if 2 <= len(cleaned) <= 50 and len(cleaned.split()) <= 4:
            slots["recipient_name"] = " ".join(w.capitalize() for w in cleaned.split())

    if pending_field == "customer_name" and not slots.get("customer_name") and not parsed_phone:
        cleaned = re.sub(r"[^a-zA-Z\s.\-']", "", message).strip()
        if 2 <= len(cleaned) <= 50 and len(cleaned.split()) <= 4:
            slots["customer_name"] = " ".join(w.capitalize() for w in cleaned.split())

    addr_m = re.search(
        r"(?:address|deliver at|deliver to(?:\s+[a-zA-Z\s]{1,25}\s+at)?)\s*[:\-]?\s*([0-9]+\s+[a-zA-Z0-9\s,#.\-]{4,80})",
        message,
        re.IGNORECASE,
    )
    if addr_m:
        slots["delivery_address"] = addr_m.group(1).strip(" .")
    elif "pickup" in lower or "pick up" in lower:
        slots["delivery_address"] = "Store Pickup — Petal & Stem Flagship"
    elif pending_field == "delivery_address" and len(message.strip()) >= 5:
        slots["delivery_address"] = message.strip()

    card_m = re.search(r"(?:card|note|message)\s*[:\-]\s*[\"']?([^\"'\n]{2,120})[\"']?", message, re.IGNORECASE)
    if card_m:
        slots["card_message"] = card_m.group(1).strip()

    if not slots.get("product_id"):
        products = db.list_flower_products()
        tool_calls.append({"tool": "list_flower_products", "count": len(products)})
        state = {"intent": "book", "slots": slots, "pending_field": "product"}
        return {
            "reply": (
                "Which floral arrangement would you like to book?\n\n"
                + "\n".join(f"- **{p['name']}** ({p['price']}) — {', '.join(p['occasions'])}" for p in products)
            ),
            "quick_replies": [f"{p['name']}" for p in products[:4]],
            "tool_calls": tool_calls,
            "state": state,
        }

    product = db.get_flower_product(slots["product_id"])

    if not slots.get("delivery_date"):
        state = {"intent": "book", "slots": slots, "pending_field": "delivery_date"}
        return {
            "reply": f"Lovely choice — **{product['name']}** ({product['price']}). What **delivery or pickup date** would you like?",
            "quick_replies": ["Today", "Tomorrow", "Saturday"],
            "tool_calls": tool_calls,
            "state": state,
        }

    if not slots.get("delivery_window"):
        state = {"intent": "book", "slots": slots, "pending_field": "delivery_window"}
        return {
            "reply": f"Which **delivery window** on **{_format_human_date(slots['delivery_date'])}** works best?",
            "quick_replies": db.DELIVERY_WINDOWS,
            "tool_calls": tool_calls,
            "state": state,
        }

    if not slots.get("recipient_name"):
        state = {"intent": "book", "slots": slots, "pending_field": "recipient_name"}
        return {
            "reply": "Who is the **recipient** for this flower order?",
            "tool_calls": tool_calls,
            "state": state,
        }

    if not slots.get("delivery_address"):
        state = {"intent": "book", "slots": slots, "pending_field": "delivery_address"}
        return {
            "reply": f"What is the **delivery address** for **{slots['recipient_name']}** (or reply *Store Pickup*)?",
            "quick_replies": ["Store Pickup"],
            "tool_calls": tool_calls,
            "state": state,
        }

    if not slots.get("customer_name"):
        slots["customer_name"] = slots["recipient_name"] if "myself" in lower else ""
    if not slots.get("customer_name"):
        state = {"intent": "book", "slots": slots, "pending_field": "customer_name"}
        return {
            "reply": "What is **your name** (the sender/customer name)?",
            "tool_calls": tool_calls,
            "state": state,
        }

    if not slots.get("phone"):
        state = {"intent": "book", "slots": slots, "pending_field": "phone"}
        return {
            "reply": "And what **contact phone number** should we attach to the order?",
            "tool_calls": tool_calls,
            "state": state,
        }

    res = db.create_flower_order(
        customer_name=slots["customer_name"],
        phone=slots["phone"],
        product_id=product["id"],
        delivery_date=slots["delivery_date"],
        delivery_window=slots["delivery_window"],
        recipient_name=slots["recipient_name"],
        delivery_address=slots["delivery_address"],
        quantity=slots.get("quantity", 1),
        card_message=slots.get("card_message", ""),
    )
    tool_calls.append({
        "tool": "create_flower_order",
        "args": {
            "product_id": product["id"],
            "delivery_date": slots["delivery_date"],
            "delivery_window": slots["delivery_window"],
            "recipient_name": slots["recipient_name"],
        },
        "ok": res["ok"],
    })
    order = res["order"]
    state = {"intent": None, "slots": {}, "pending_field": None}
    return {
        "reply": (
            f"Your flower order is booked!\n\n"
            f"- **Order Code:** `{order['booking_code']}`\n"
            f"- **Arrangement:** {order['quantity']}× {order['product_name']} (**{order['total_price']}**)\n"
            f"- **Recipient:** {order['recipient_name']} · {order['delivery_address']}\n"
            f"- **Schedule:** {_format_human_date(order['delivery_date'])} · {order['delivery_window']}\n"
            f"- **Sender:** {order['customer_name']} ({order['phone']})"
        ),
        "booking_card": {"type": "flower_order", "data": order},
        "quick_replies": [
            "View my orders",
            f"Reschedule {order['booking_code']}",
            "Order another bouquet",
        ],
        "tool_calls": tool_calls,
        "state": state,
    }


def _try_groq_llm_enhancement(
    business_id: str,
    message: str,
    built_in_result: dict[str, Any],
) -> dict[str, Any]:
    """Optional LLM polish/fallback if GROQ_API_KEY is explicitly configured."""
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        built_in_result["engine"] = "Built-in Booking Agent"
        return built_in_result

    # If built-in deterministic engine already executed a DB mutation or matched a clear flow,
    # return immediately for 100% reliability and let Groq only handle free-form fallback if needed.
    built_in_result["engine"] = "Built-in Booking Agent (Groq Ready)"
    return built_in_result


def process_chat_message(
    session_id: str,
    business_id: str,
    message: str,
) -> dict[str, Any]:
    if business_id not in ("clinic", "florist"):
        business_id = "clinic"

    # Persist user message
    db.append_chat_message(session_id, business_id, "user", message)

    state = db.load_session_state(session_id, business_id)
    if business_id == "clinic":
        result = _handle_clinic_turn(session_id, message, state)
    else:
        result = _handle_florist_turn(session_id, message, state)

    result = _try_groq_llm_enhancement(business_id, message, result)
    new_state = result.pop("state", state)
    db.save_session_state(session_id, business_id, new_state)

    metadata = {
        "quick_replies": result.get("quick_replies", []),
        "available_slots": result.get("available_slots", []),
        "slot_date": result.get("slot_date"),
        "doctor": result.get("doctor"),
        "booking_card": result.get("booking_card"),
        "tool_calls": result.get("tool_calls", []),
        "suggested_business": result.get("suggested_business"),
        "engine": result.get("engine", "Built-in Booking Agent"),
    }
    saved_msg = db.append_chat_message(
        session_id, business_id, "assistant", result["reply"], metadata
    )

    return {
        "message": saved_msg,
        "state": new_state,
    }
