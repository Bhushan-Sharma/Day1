"""Generic input validation helpers shared by both domains.

Domain-specific rules live in domains/<business>/validation.py so that clinic
and Flourish rules never mix.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import List, Optional, Tuple

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")


def parse_date(value: object, field_name: str, errors: List[str]) -> Optional[date]:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{field_name} is required (YYYY-MM-DD).")
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        errors.append(f"{field_name} must be a date in YYYY-MM-DD format, got {value!r}.")
        return None


def parse_datetime(value: object, field_name: str, errors: List[str]) -> Optional[datetime]:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{field_name} is required (YYYY-MM-DDTHH:MM).")
        return None
    try:
        return datetime.fromisoformat(value.strip())
    except ValueError:
        errors.append(f"{field_name} must be an ISO datetime like 2026-12-12T11:30, got {value!r}.")
        return None


def normalize_phone(value: object) -> Tuple[Optional[str], Optional[str]]:
    """Returns (normalized_e164ish, error)."""
    if not isinstance(value, str) or not value.strip():
        return None, "phone is required."
    digits = re.sub(r"[^\d+]", "", value)
    if digits.startswith("+"):
        core = digits[1:]
    else:
        core = digits
        if len(core) == 10:  # assume North American number without country code
            core = "1" + core
    if not core.isdigit() or not 8 <= len(core) <= 15:
        return None, f"phone {value!r} does not look like a valid phone number."
    return "+" + core, None


def validate_email(value: object, required: bool, errors: List[str]) -> Optional[str]:
    if value in (None, ""):
        if required:
            errors.append("email is required.")
        return None
    if not isinstance(value, str) or not EMAIL_RE.match(value.strip()):
        errors.append(f"email {value!r} is not a valid email address.")
        return None
    return value.strip()


def validate_name(value: object, errors: List[str]) -> Optional[str]:
    if not isinstance(value, str) or len(value.strip()) < 2 or " " not in value.strip():
        errors.append("full_name is required (first and last name).")
        return None
    return " ".join(value.split())


def require_str(args: dict, key: str, errors: List[str]) -> Optional[str]:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{key} is required.")
        return None
    return value.strip()
