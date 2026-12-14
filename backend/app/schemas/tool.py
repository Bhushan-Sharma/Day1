from typing import Any, Literal

from pydantic import BaseModel


class ToolOut(BaseModel):
    name: str
    description: str
    domain: str
    side_effect: Literal["read", "write", "financial"]
    source: str
    is_mock: bool
    input_schema: dict[str, Any]
