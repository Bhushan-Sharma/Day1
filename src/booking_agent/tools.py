"""Tools the agent can call. Auth is enforced here, never in the prompt."""
from __future__ import annotations

from datetime import date

from strands import tool

from .store import RESTAURANTS, BookingStore

# Tools that change state: a human must approve these (see guardrails.py).
SENSITIVE_TOOLS = {"create_booking", "cancel_booking"}


def make_tools(store: BookingStore, customer_id: str):
    @tool
    def get_current_date() -> str:
        """Return today's date (YYYY-MM-DD). Use it to resolve 'tomorrow', 'Friday', etc."""
        return date.today().isoformat()

    @tool
    def search_availability(date: str, party_size: int, cuisine: str = "",
                            time_from: str = "00:00", time_to: str = "23:59") -> list:
        """Find open tables. date=YYYY-MM-DD, times are 24h HH:MM. cuisine is optional
        (indian, italian, japanese). Returns an empty list when nothing fits, so widen the
        search (other dates/times/cuisines) and try again."""
        return store.search(date, party_size, cuisine, time_from, time_to)

    @tool
    def get_restaurant_policy(restaurant_id: str) -> str:
        """Cancellation and booking policy for a restaurant (r1, r2, r3)."""
        r = RESTAURANTS.get(restaurant_id)
        return r["policy"] if r else "Unknown restaurant."

    @tool
    def hold_slot(slot_id: str) -> dict:
        """Temporarily hold a slot for 10 minutes while the customer decides."""
        return store.hold(slot_id, customer_id)

    @tool
    def create_booking(hold_id: str, customer_name: str, party_size: int) -> dict:
        """Confirm a held slot. Requires human approval. Call only after the customer
        has agreed to the exact restaurant, date, time and party size."""
        return store.confirm(hold_id, customer_id, customer_name, party_size)

    @tool
    def list_my_bookings() -> list:
        """List the current customer's confirmed bookings."""
        return store.list_bookings(customer_id)

    @tool
    def cancel_booking(booking_id: str) -> dict:
        """Cancel one of the current customer's bookings. Requires human approval."""
        return store.cancel(booking_id, customer_id)

    @tool
    def handoff_to_human(reason: str) -> str:
        """Escalate to staff for requests you cannot or should not handle
        (large parties, complaints, payment issues, anything unclear or risky)."""
        return f"Escalated to a human agent. Reason: {reason}"

    return [get_current_date, search_availability, get_restaurant_policy, hold_slot,
            create_booking, list_my_bookings, cancel_booking, handoff_to_human]
