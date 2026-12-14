import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    tool_name: str
    side_effect: str
    status: str
    is_mock: bool
    summary: dict[str, Any]
    args_hash: str
    expires_at: datetime
    created_at: datetime
    decided_at: datetime | None
    completed_at: datetime | None
    outcome_message: str | None
    error_code: str | None


class ActionConfirm(BaseModel):
    args_hash: str = Field(
        min_length=64, max_length=64, description="The args_hash shown on the card."
    )
    confirm_total: str | None = Field(
        default=None, max_length=64, description="FINANCIAL actions: the exact total shown."
    )
