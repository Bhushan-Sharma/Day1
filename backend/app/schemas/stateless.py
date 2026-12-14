from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

from app.schemas.user import _timezone_or_none


class StatelessMessage(BaseModel):
    role: Literal["user", "assistant"]
    # Assistant replies can be long; user messages are limited again in the service.
    content: str = Field(max_length=20_000)
    status: Literal["complete", "interrupted", "error"] = "complete"


class StatelessChatRequest(BaseModel):
    """The whole conversation, kept by the browser. Nothing is stored on the server."""

    messages: list[StatelessMessage] = Field(min_length=1, max_length=60)
    timezone: Annotated[str | None, BeforeValidator(_timezone_or_none)] = None
