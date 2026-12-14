"""Turn 'today', 'tomorrow', 'saturday' or '2026-12-13' into a real date."""

from __future__ import annotations

from datetime import date, timedelta

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def resolve_date(text: str, today: date) -> date:
    """`today` must be the current date at the location. Raises ValueError if not understood."""
    value = (text or "").strip().lower()
    if value in ("", "today", "now", "tonight", "this evening", "this morning", "this afternoon"):
        return today
    if value == "tomorrow":
        return today + timedelta(days=1)
    if value == "day after tomorrow":
        return today + timedelta(days=2)

    name = value.removeprefix("this ").removeprefix("next ").removeprefix("on ")
    for index, weekday in enumerate(WEEKDAYS):
        if name == weekday or name == weekday[:3]:
            return today + timedelta(days=(index - today.weekday()) % 7)  # today counts

    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(
            f"I could not understand the date '{text}'. Use today, tomorrow, a weekday name or YYYY-MM-DD."
        ) from None
