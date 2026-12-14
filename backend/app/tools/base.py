"""Tool contract.

A tool is a typed, registered capability the agent may call. The LLM never runs code or
makes HTTP requests itself: it can only *request* a registered tool by name with JSON
arguments, which are validated against the tool's input model before anything runs.

Side-effect levels decide who may trigger a tool:
- READ:      no external effect (lookups). The agent may call these directly.
- WRITE:     changes something outside the platform (create/cancel a booking).
- FINANCIAL: moves money. WRITE and FINANCIAL tools never run from an LLM tool call;
             they run only through a user-confirmed action proposal (Phase 6).
"""

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Generic, TypeVar

from pydantic import BaseModel, Field

from app.core.config import Settings

In = TypeVar("In", bound=BaseModel)
Out = TypeVar("Out", bound=BaseModel)


class SideEffect(StrEnum):
    READ = "read"
    WRITE = "write"
    FINANCIAL = "financial"


@dataclass(frozen=True)
class ToolContext:
    user_id: uuid.UUID | None
    conversation_id: uuid.UUID | None
    timezone: str
    now: datetime
    # Set for confirmed side-effecting calls; tools must pass it to the provider so a
    # repeated request can never create a second booking.
    idempotency_key: str | None = None


class SummaryItem(BaseModel):
    label: str
    value: str


class ActionSummary(BaseModel):
    """What the user sees on a confirmation card. Built from validated arguments only."""

    title: str = Field(max_length=200)
    details: list[SummaryItem] = Field(default_factory=list)
    # FINANCIAL actions: the exact amount the user must acknowledge, e.g. "INR 2,400.00".
    total: str | None = None
    warnings: list[str] = Field(default_factory=list)


class ActionOutcome(BaseModel):
    """User-facing description of a completed action."""

    message: str
    reference: str | None = None  # e.g. a booking confirmation code


class ToolError(Exception):
    """Expected failure reported back to the agent (e.g. location_not_found).

    `retryable=True` marks transient faults (timeouts, 5xx) that READ tools may retry."""

    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class Tool(ABC, Generic[In, Out]):  # noqa: UP046 - ClassVar-typed models need TypeVars
    name: ClassVar[str]
    description: ClassVar[str]
    domain: ClassVar[str]
    input_model: ClassVar[type[BaseModel]]
    output_model: ClassVar[type[BaseModel]]
    # Short label for the UI, e.g. "Checking the current time".
    activity_label: ClassVar[str]
    # Human-readable data source shown with results.
    source: ClassVar[str]

    side_effect: ClassVar[SideEffect] = SideEffect.READ
    timeout_seconds: ClassVar[float] = 10.0
    max_attempts: ClassVar[int] = 2  # applies to READ tools only
    cache_ttl_seconds: ClassVar[int | None] = None
    # Input fields never written to logs/DB (personal data, tokens).
    redact_fields: ClassVar[tuple[str, ...]] = ()
    # Settings attributes that must be set (API keys) for the tool to be enabled.
    required_settings: ClassVar[tuple[str, ...]] = ()
    # Mock tools return fake data. They are only registered when ENABLE_MOCK_TOOLS=true
    # and never in production; their results are labelled as mock data.
    is_mock: ClassVar[bool] = False
    version: ClassVar[str] = "1"
    # WRITE/FINANCIAL tools: how long a proposal stays confirmable.
    confirmation_ttl_seconds: ClassVar[int] = 900

    @abstractmethod
    async def run(self, args: In, ctx: ToolContext) -> Out: ...

    def describe(self, args: In) -> ActionSummary:
        """Confirmation card for a WRITE/FINANCIAL call. Override for a clear summary."""
        details = [
            SummaryItem(label=name.replace("_", " ").capitalize(), value=str(value))
            for name, value in args.model_dump(mode="json").items()
            if value not in (None, "", [], {})
        ]
        return ActionSummary(title=self.activity_label, details=details)

    def describe_outcome(self, data: dict[str, Any]) -> ActionOutcome:
        return ActionOutcome(message="Done.")

    def ui_block(self, data: dict[str, Any]) -> dict[str, Any] | None:
        """Optional typed UI card built from a successful result's validated data.

        The orchestrator adds `source`, `retrieved_at` and `is_mock` to it."""
        return None

    def is_configured(self, settings: Settings) -> bool:
        return all(getattr(settings, attr, None) for attr in self.required_settings)

    def llm_spec(self) -> dict[str, Any]:
        """OpenAI-style function schema; LangChain converts it for each provider."""
        from langchain_core.utils.function_calling import convert_to_openai_tool

        spec = convert_to_openai_tool(self.input_model)
        spec["function"]["name"] = self.name
        spec["function"]["description"] = self.description
        return spec


AnyTool = Tool[Any, Any]
