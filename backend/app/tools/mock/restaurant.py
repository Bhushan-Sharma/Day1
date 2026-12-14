"""DEV-ONLY mock: books nothing. Lets the proposal/confirmation flow be exercised before
the real restaurant integration (Phase 7). Registered only when ENABLE_MOCK_TOOLS=true and
never in production; every result, card and outcome is labelled as mock."""

import hashlib
from datetime import date as Date
from datetime import time as Time
from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import (
    ActionOutcome,
    ActionSummary,
    SideEffect,
    SummaryItem,
    Tool,
    ToolContext,
    ToolError,
)


class BookTableInput(BaseModel):
    restaurant_name: str = Field(min_length=1, max_length=120)
    restaurant_id: str | None = Field(default=None, max_length=80)
    city: str = Field(min_length=1, max_length=80)
    date: Date = Field(description="Reservation date (YYYY-MM-DD).")
    time: Time = Field(description="Reservation time, 24h local (HH:MM).")
    party_size: int = Field(ge=1, le=20)
    guest_name: str = Field(min_length=1, max_length=80, description="Name for the booking.")
    special_requests: str | None = Field(default=None, max_length=300)


class BookTableOutput(BaseModel):
    status: str
    confirmation_code: str
    restaurant_name: str
    date: str
    time: str
    party_size: int


class MockBookTableTool(Tool[BookTableInput, BookTableOutput]):
    name = "book_restaurant_table"
    description = (
        "Reserve a table at a named restaurant. Creates a proposal the user must confirm; "
        "only call it once you have every required detail from the user. "
        "MOCK integration for development: no real reservation is made."
    )
    domain = "restaurant_booking"
    input_model = BookTableInput
    output_model = BookTableOutput
    activity_label = "Preparing a table reservation"
    source = "Mock restaurant provider (development only)"
    side_effect = SideEffect.WRITE
    is_mock = True
    redact_fields = ("guest_name",)

    async def run(self, args: BookTableInput, ctx: ToolContext) -> BookTableOutput:
        if args.date < ctx.now.date():
            raise ToolError("date_in_past", "That date has already passed.")
        # Deterministic from the idempotency key: a repeat request gets the same booking.
        digest = hashlib.sha256((ctx.idempotency_key or "").encode()).hexdigest()[:6].upper()
        return BookTableOutput(
            status="confirmed",
            confirmation_code=f"MOCK-{digest}",
            restaurant_name=args.restaurant_name,
            date=args.date.isoformat(),
            time=args.time.strftime("%H:%M"),
            party_size=args.party_size,
        )

    def describe(self, args: BookTableInput) -> ActionSummary:
        details = [
            SummaryItem(label="Restaurant", value=f"{args.restaurant_name}, {args.city}"),
            SummaryItem(label="Date", value=args.date.strftime("%A, %d %B %Y")),
            SummaryItem(label="Time", value=args.time.strftime("%H:%M")),
            SummaryItem(label="Guests", value=str(args.party_size)),
            SummaryItem(label="Name", value=args.guest_name),
        ]
        if args.special_requests:
            details.append(SummaryItem(label="Requests", value=args.special_requests))
        return ActionSummary(
            title=f"Book a table at {args.restaurant_name}",
            details=details,
            warnings=["Mock integration: no real reservation will be made."],
        )

    def describe_outcome(self, data: dict[str, Any]) -> ActionOutcome:
        return ActionOutcome(
            message=(
                f"Table for {data['party_size']} at {data['restaurant_name']} on "
                f"{data['date']} at {data['time']} is booked."
            ),
            reference=data["confirmation_code"],
        )
