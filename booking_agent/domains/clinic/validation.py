"""Clinic-specific validation rules (mirrors the clinic backend; the backend stays authoritative)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from ...validation import normalize_phone, parse_date, validate_email, validate_name

SLOT_MINUTES = 30
MIN_LEAD_MINUTES = 60
MAX_DAYS_AHEAD = 60
MAX_RANGE_DAYS = 14


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def validate_slot_start(start: datetime, now: datetime) -> List[str]:
    errors = []
    if start.minute % SLOT_MINUTES or start.second:
        errors.append("start must be on a 30-minute boundary (e.g. 10:00 or 10:30).")
    if start < now + timedelta(minutes=MIN_LEAD_MINUTES):
        errors.append(f"Appointments must start at least {MIN_LEAD_MINUTES} minutes from now.")
    if start.date() > now.date() + timedelta(days=MAX_DAYS_AHEAD):
        errors.append(f"Appointments can be booked at most {MAX_DAYS_AHEAD} days ahead.")
    return errors


def validate_new_patient(data: Any, today: date) -> Tuple[List[str], Optional[Dict[str, Any]]]:
    errors: List[str] = []
    if not isinstance(data, dict):
        return ["new_patient must be an object with full_name, date_of_birth and phone."], None
    name = validate_name(data.get("full_name"), errors)
    dob = parse_date(data.get("date_of_birth"), "date_of_birth", errors)
    if dob and dob >= today:
        errors.append("date_of_birth must be in the past.")
    if dob and age_on(dob, today) > 120:
        errors.append("date_of_birth looks incorrect.")
    phone, phone_err = normalize_phone(data.get("phone"))
    if phone_err:
        errors.append(phone_err)
    email = validate_email(data.get("email"), required=False, errors=errors)
    if errors:
        return errors, None
    return [], {"full_name": name, "date_of_birth": dob.isoformat(), "phone": phone, "email": email}
