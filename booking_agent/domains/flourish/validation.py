"""Flourish-specific validation rules (mirrors the Flourish backend; the backend stays authoritative)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from ...validation import normalize_phone, validate_email, validate_name

MIN_LEAD_HOURS = 2
MAX_DAYS_AHEAD = 90
MAX_RANGE_DAYS = 31


def validate_seats(value: Any, max_per_booking: int) -> List[str]:
    if isinstance(value, bool) or not isinstance(value, int):
        return ["seats must be a whole number."]
    if value < 1:
        return ["seats must be at least 1."]
    if value > max_per_booking:
        return [f"At most {max_per_booking} seats can be booked at once for this class."]
    return []


def validate_session_start(start: datetime, now: datetime) -> List[str]:
    if start < now + timedelta(hours=MIN_LEAD_HOURS):
        return [f"Bookings close {MIN_LEAD_HOURS} hours before the class starts."]
    if start.date() > now.date() + timedelta(days=MAX_DAYS_AHEAD):
        return [f"Classes can be booked at most {MAX_DAYS_AHEAD} days ahead."]
    return []


def validate_new_customer(data: Any) -> Tuple[List[str], Optional[Dict[str, Any]]]:
    errors: List[str] = []
    if not isinstance(data, dict):
        return ["new_customer must be an object with full_name and email (phone optional)."], None
    name = validate_name(data.get("full_name"), errors)
    email = validate_email(data.get("email"), required=True, errors=errors)
    phone = None
    if data.get("phone"):
        phone, phone_err = normalize_phone(data.get("phone"))
        if phone_err:
            errors.append(phone_err)
    if errors:
        return errors, None
    return [], {"full_name": name, "email": email, "phone": phone}
