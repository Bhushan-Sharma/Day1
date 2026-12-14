import uuid
from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, StringConstraints


def _valid_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("must be a valid IANA timezone, e.g. 'Asia/Kolkata'") from exc
    return value


Timezone = Annotated[str, AfterValidator(_valid_timezone)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str | None
    timezone: str
    locale: str
    created_at: datetime


def _timezone_or_none(value: object) -> str | None:
    # Browser-reported timezones must never block starting a session: unknown -> UTC.
    if not isinstance(value, str):
        return None
    try:
        return _valid_timezone(value)
    except ValueError:
        return None


class SessionStart(BaseModel):
    """Browser-detected timezone, used only when a new guest is created."""

    timezone: Annotated[str | None, BeforeValidator(_timezone_or_none)] = None


class SessionOut(BaseModel):
    user: UserOut
    created: bool


class UserUpdate(BaseModel):
    name: Name | None = None
    timezone: Timezone | None = None
    locale: Annotated[str, StringConstraints(min_length=2, max_length=16)] | None = None
