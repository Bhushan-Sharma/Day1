import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str | None
    last_message_at: datetime
    created_at: datetime


class ConversationCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None


class ConversationUpdate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ConversationList(BaseModel):
    items: list[ConversationOut]
    next_before: datetime | None = Field(
        description="Pass as `before` to fetch the next page; null when there are no more."
    )


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    status: Literal["complete", "interrupted", "error"]
    blocks: list[dict[str, Any]] | None = None
    created_at: datetime


class MessageCreate(BaseModel):
    # Upper bound is enforced again (configurable) in the chat service.
    content: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)
    ]
