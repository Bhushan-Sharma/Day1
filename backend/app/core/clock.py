"""Single source of 'now' so tests and date resolution can rely on tz-aware UTC times."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)
