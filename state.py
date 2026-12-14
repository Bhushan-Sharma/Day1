"""LangGraph state and the Pydantic schema the LLM must fill for every user turn."""
from __future__ import annotations

from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

IntentName = Literal[
    "book_appointment", "place_order", "search_products", "check_availability",
    "provide_information", "cancel_request", "smalltalk", "unknown",
]
START_INTENTS = {"book_appointment", "place_order", "search_products", "check_availability"}

# workflow stages
IDLE, COLLECTING, AWAITING_CONFIRMATION, EXECUTING = "idle", "collecting", "awaiting_confirmation", "executing"
COMPLETED, CANCELLED, FAILED = "completed", "cancelled", "failed"
TERMINAL_STAGES = {COMPLETED, CANCELLED, FAILED}


class IntentResult(BaseModel):
    """Structured reading of ONE user message (only what the user said in it)."""

    intent: IntentName = Field(
        description=(
            "book_appointment: wants a clinic appointment; place_order: wants to order flowers; "
            "search_products: asks what flowers exist/are in stock; check_availability: asks about open slots; "
            "provide_information: answers a question the agent asked or adds/changes details; "
            "cancel_request: abandons/cancels what is in progress; smalltalk: greeting/thanks; unknown: anything else."
        )
    )
    domain: Literal["clinic", "florist", "unknown"] = Field(
        description="Business domain the message is about. 'unknown' if it cannot be told."
    )
    confirmation: Literal["yes", "no", "none"] = Field(
        "none",
        description=(
            "yes/no ONLY if the user is plainly answering a pending confirmation question with a bare yes/no. "
            "'none' if they also change any detail (e.g. 'yes but at 3pm') or are not answering it."
        ),
    )
    service: str | None = Field(None, description="Clinic service CODE from the catalogue, e.g. dental_cleaning")
    doctor_name: str | None = Field(None, description="Doctor the user asked for, if any")
    date: str | None = Field(
        None, description="Appointment date or delivery date as ISO YYYY-MM-DD (resolve 'tomorrow' etc. using today's date)"
    )
    time_preference: str | None = Field(
        None, description="'morning', 'afternoon', 'evening', 'any', or exact 24h 'HH:MM'"
    )
    full_name: str | None = Field(None, description="The user's own full name, if stated")
    phone: str | None = Field(None, description="The user's phone number, if stated")
    product: str | None = Field(
        None, description="Florist product: catalogue CODE if it matches (e.g. red_roses), else the user's words"
    )
    quantity: int | None = Field(None, description="Number of units to order")
    delivery_address: str | None = Field(None, description="Delivery address for a flower order")



class AgentState(TypedDict, total=False):
    # conversation
    messages: Annotated[list[AnyMessage], add_messages]
    # runtime / application context (explicit inputs from the host app)
    environment: str            # clinic | florist | unknown
    user_id: str | None         # logged-in patient / customer id, if any
    domain: str                 # resolved domain for this thread (sticky)
    # per-turn
    intent: dict
    turn_applied: bool
    route: str
    next_action: str            # collect | tool | validate | respond
    current_step: str | None
    current_call: dict | None
    error: dict | None
    error_route: str
    retry_count: int
    replans: int
    response_kind: str | None
    response_data: dict
    response: str
    # workflow memory (persists across turns)
    slots: dict                 # extracted/collected parameters
    results: dict               # tool outputs & derived data (patient, slots, product, ...)
    pending_action: dict | None  # exact operation awaiting explicit confirmation
    confirmed: bool
    awaiting: list              # slots the agent last asked about
    stage: str
    booking_status: str         # none | pending_confirmation | confirmed | cancelled | failed
    booking: dict | None        # DB-verified record of the finished booking/order
