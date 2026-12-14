"""Runtime Context Manager.

The host application tells the agent which business environment it runs in.
That value - not keywords in the user's message - decides which playbook,
tools and business rules are available.

* ``clinic``   - embedded in the Clinic Management app. Only clinic tools/rules.
* ``flourish`` - embedded in the Flourish app. Only Flourish tools/rules.
* ``auto``     - a shared front door (e.g. a company portal) serving both
                 businesses. The agent starts with NO business tools and must
                 establish the business with the user (select_business_context)
                 before any business tool becomes available.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional
from zoneinfo import ZoneInfo

BUSINESS_ENVIRONMENTS = ("clinic", "flourish")
ENVIRONMENT_TYPES = BUSINESS_ENVIRONMENTS + ("auto",)

BUSINESS_LABELS = {
    "clinic": "Clinic appointments",
    "flourish": "Flourish classes",
}


class Clock:
    """Wall clock in the business timezone (naive local datetimes, minute precision)."""

    def __init__(self, timezone: str = "UTC", now_fn: Optional[Callable[[], datetime]] = None):
        self.timezone = timezone
        self._tz = ZoneInfo(timezone)
        self._now_fn = now_fn

    def now(self) -> datetime:
        if self._now_fn:
            return self._now_fn()
        return datetime.now(self._tz).replace(tzinfo=None, second=0, microsecond=0)


class FixedClock(Clock):
    def __init__(self, fixed: datetime, timezone: str = "UTC"):
        super().__init__(timezone, now_fn=lambda: fixed)
        self.fixed = fixed


@dataclass
class RuntimeContext:
    environment_type: str
    active_environment: Optional[str] = None
    locked: bool = field(init=False)

    def __post_init__(self) -> None:
        if self.environment_type not in ENVIRONMENT_TYPES:
            raise ValueError(
                f"environment_type must be one of {ENVIRONMENT_TYPES}, got {self.environment_type!r}"
            )
        self.locked = self.environment_type != "auto"
        if self.locked:
            self.active_environment = self.environment_type

    def can_switch(self) -> bool:
        return not self.locked

    def switch_to(self, environment: str) -> None:
        if environment not in BUSINESS_ENVIRONMENTS:
            raise ValueError(f"Unknown business environment {environment!r}")
        if self.locked and environment != self.environment_type:
            raise PermissionError(
                f"This deployment is locked to '{self.environment_type}'; cannot switch to '{environment}'."
            )
        self.active_environment = environment

    def describe(self) -> str:
        if self.locked:
            return f"{self.active_environment} (set by the host application; cannot be changed)"
        if self.active_environment:
            return f"{self.active_environment} (selected in conversation; may be switched if the user asks)"
        return "not yet determined (shared portal serving clinic and Flourish)"
