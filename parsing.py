"""Deterministic parsing/normalisation helpers (dates, times, phones, quantities).

The LLM extracts *what the user said*; this module turns it into validated,
canonical values. It is also what powers the offline rule-based detector.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}
MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_MONTH_RE = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_WEEKDAY_RE = r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues?|wed|thur?s?|fri|sat|sun)"
NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "dozen": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "fifty": 50, "hundred": 100,
}


# --------------------------------------------------------------------- dates
def find_date(text: str, today: date) -> tuple[date, tuple[int, int]] | None:
    """Find a date expression in free text. Returns (date, (start, end)) or None."""
    t = text.lower()

    def hit(m: re.Match, d: date):
        return d, m.span()

    if m := re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t):
        try:
            return hit(m, date(int(m[1]), int(m[2]), int(m[3])))
        except ValueError:
            return None
    if m := re.search(r"\bday after tomorrow\b", t):
        return hit(m, today + timedelta(days=2))
    if m := re.search(r"\b(tomorrow|tmrw|tmr)\b", t):
        return hit(m, today + timedelta(days=1))
    if m := re.search(r"\b(today|tonight)\b", t):
        return hit(m, today)
    if m := re.search(r"\bin (\d{1,2}) days?\b", t):
        return hit(m, today + timedelta(days=int(m[1])))
    if m := re.search(r"\bnext week\b", t):
        return hit(m, today + timedelta(days=7))
    if m := re.search(rf"\b(next |this |on )?{_WEEKDAY_RE}\b", t):
        wd = WEEKDAYS[m[2]]
        delta = (wd - today.weekday()) % 7
        if m[1] == "next " and delta == 0:
            delta = 7  # "next friday" said on a friday means a week later
        return hit(m, today + timedelta(days=delta))
    # "Dec 20", "December 20th, 2026"
    if m := re.search(rf"\b{_MONTH_RE}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", t):
        d = _build(m[1], int(m[2]), m[3], today)
        if d:
            return hit(m, d)
    # "20 Dec", "20th of December 2026"
    if m := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH_RE}\b(?:,?\s+(\d{{4}}))?", t):
        d = _build(m[2], int(m[1]), m[3], today)
        if d:
            return hit(m, d)
    # 12/20 or 12/20/2026 (month first)
    if m := re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t):
        year = int(m[3]) + (2000 if m[3] and len(m[3]) == 2 else 0) if m[3] else None
        try:
            d = date(year or today.year, int(m[1]), int(m[2]))
            if not year and d < today:
                d = d.replace(year=d.year + 1)
            return hit(m, d)
        except ValueError:
            return None
    return None


def _build(month: str, day: int, year: str | None, today: date) -> date | None:
    try:
        mon = MONTHS[month[:3]]
        d = date(int(year) if year else today.year, mon, day)
        if not year and d < today:
            d = d.replace(year=d.year + 1)
        return d
    except (ValueError, KeyError):
        return None


def resolve_date(text: str, today: date) -> date | None:
    found = find_date(text, today)
    return found[0] if found else None


def normalize_date(value: str, today: date) -> tuple[str | None, str | None]:
    """Return (iso_date, error). Rejects unparseable and past dates."""
    d = resolve_date(str(value), today)
    if d is None:
        return None, f"I couldn't understand the date \"{value}\"."
    if d < today:
        return None, f"{fmt_date(d.isoformat())} is in the past."
    return d.isoformat(), None


# --------------------------------------------------------------------- times
def period_of(hhmm: str) -> str:
    h = int(hhmm[:2])
    return "morning" if h < 12 else "afternoon" if h < 17 else "evening"


def normalize_time_pref(text: str) -> str | None:
    """-> 'morning' | 'afternoon' | 'evening' | 'any' | 'HH:MM' | None."""
    t = str(text).strip().lower()
    if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
        return t
    if m := re.search(r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(a\.?m\.?|p\.?m\.?)", t):
        h, mi, ap = int(m[1]), int(m[2] or 0), m[3][0]
        h = (h % 12) + (12 if ap == "p" else 0)
        return f"{h:02d}:{mi:02d}"
    if m := re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t):
        return f"{int(m[1]):02d}:{m[2]}"
    if re.search(r"\bnoon\b", t):
        return "12:00"
    if re.search(r"\bmorning\b", t):
        return "morning"
    if re.search(r"\bafternoon\b", t):
        return "afternoon"
    if re.search(r"\b(evening|night)\b", t):
        return "evening"
    if re.search(r"\b(any ?time|any|whenever|no preference|flexible|doesn'?t matter|earliest)\b", t):
        return "any"
    if m := re.search(r"\bat (\d{1,2})\b", t):
        h = int(m[1])
        if 1 <= h <= 6:
            h += 12
        if 7 <= h <= 23:
            return f"{h:02d}:00"
    return None


def matches_time_pref(hhmm: str, pref: str | None) -> bool:
    if not pref or pref == "any":
        return True
    if pref in ("morning", "afternoon", "evening"):
        return period_of(hhmm) == pref
    return hhmm == pref


# ------------------------------------------------------------ other scalars
def extract_phone(text: str) -> str | None:
    m = re.search(r"(\+?\d[\d\s().-]{5,}\d)", text)
    return normalize_phone(m[1]) if m else None


def normalize_phone(value: str) -> str | None:
    digits = re.sub(r"\D", "", str(value))
    return digits if 7 <= len(digits) <= 15 else None


def normalize_quantity(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value) if value == int(value) else None
    s = str(value).strip().lower()
    if re.fullmatch(r"\d+", s):
        return int(s)
    if s in NUMBER_WORDS:
        return NUMBER_WORDS[s]
    return None


def normalize_name(value: str) -> str | None:
    s = re.sub(r"\s+", " ", str(value)).strip(" .,!")
    if len(s) < 2 or not re.fullmatch(r"[A-Za-z][A-Za-z .'\-]*", s):
        return None
    return s.title() if s.islower() or s.isupper() else s


# --------------------------------------------------------------- formatting
def fmt_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.strftime('%A')}, {d.day} {d.strftime('%b %Y')}"


def fmt_time(hhmm: str) -> str:
    h, m = int(hhmm[:2]), hhmm[3:5]
    return f"{(h % 12) or 12}:{m} {'AM' if h < 12 else 'PM'}"


def money(cents_or_float: float, *, cents: bool = False) -> str:
    return f"${(cents_or_float / 100 if cents else cents_or_float):,.2f}"
