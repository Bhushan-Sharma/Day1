import asyncio
import json
import os
import secrets
from datetime import date, datetime

from agents import Agent, Runner, function_tool


RESTAURANT_NAME = "Demo Bistro"
AVAILABLE_TIMES = ("17:00", "18:00", "19:00", "20:00", "21:00")
MAX_PARTY_SIZE = 6
MAX_RESERVATIONS_PER_TIME = 2
reservations: list[dict[str, object]] = []


def _validate_request(visit_date: str, visit_time: str, party_size: int) -> str | None:
    try:
        parsed_date = date.fromisoformat(visit_date)
    except ValueError:
        return "Date must use YYYY-MM-DD format."

    if parsed_date < date.today():
        return "The reservation date cannot be in the past."
    if visit_time not in AVAILABLE_TIMES:
        return f"Choose one of these demo times: {', '.join(AVAILABLE_TIMES)}."
    if parsed_date == date.today() and visit_time <= datetime.now().strftime("%H:%M"):
        return "The reservation time must be later than the current time."
    if not 1 <= party_size <= MAX_PARTY_SIZE:
        return f"Party size must be between 1 and {MAX_PARTY_SIZE}."
    return None


def _remaining_tables(visit_date: str, visit_time: str) -> int:
    booked = sum(
        reservation["date"] == visit_date and reservation["time"] == visit_time
        for reservation in reservations
    )
    return MAX_RESERVATIONS_PER_TIME - booked


@function_tool
def check_availability(visit_date: str, visit_time: str, party_size: int) -> str:
    """Check mock table availability for a date, time, and party size."""
    error = _validate_request(visit_date, visit_time, party_size)
    if error:
        return json.dumps({"available": False, "message": error})

    remaining = _remaining_tables(visit_date, visit_time)
    alternatives = [
        time
        for time in AVAILABLE_TIMES
        if time != visit_time and _remaining_tables(visit_date, time) > 0
    ]
    return json.dumps(
        {
            "available": remaining > 0,
            "date": visit_date,
            "time": visit_time,
            "party_size": party_size,
            "remaining_tables": remaining,
            "alternative_times": alternatives,
        }
    )


@function_tool
def book_reservation(
    visit_date: str, visit_time: str, party_size: int, customer_name: str
) -> str:
    """Create a mock reservation after explicit confirmation in the terminal."""
    error = _validate_request(visit_date, visit_time, party_size)
    customer_name = customer_name.strip()
    if error:
        return json.dumps({"booked": False, "message": error})
    if not customer_name or len(customer_name) > 80:
        return json.dumps(
            {"booked": False, "message": "Provide a name up to 80 characters."}
        )
    if _remaining_tables(visit_date, visit_time) <= 0:
        return json.dumps(
            {
                "booked": False,
                "message": "That time is full. Check availability for another time.",
            }
        )

    print("\nMOCK RESERVATION CONFIRMATION")
    print(f"{customer_name} | {visit_date} at {visit_time} | {party_size} guests")
    answer = input("Create this demo booking? Type yes to confirm: ").strip().lower()
    if answer not in {"yes", "y"}:
        return json.dumps(
            {"booked": False, "message": "The reservation was not created."}
        )

    confirmation_code = secrets.token_hex(3).upper()
    reservation = {
        "confirmation_code": confirmation_code,
        "name": customer_name,
        "date": visit_date,
        "time": visit_time,
        "party_size": party_size,
    }
    reservations.append(reservation)
    return json.dumps(
        {
            "booked": True,
            "restaurant": RESTAURANT_NAME,
            **reservation,
            "note": "This is a local demo booking, not a real restaurant reservation.",
        }
    )


@function_tool
def list_reservations() -> str:
    """List mock reservations created during this run of the program."""
    return json.dumps(reservations)


agent = Agent(
    name="Restaurant Booking Agent",
    instructions=(
        f"You help users book tables at {RESTAURANT_NAME}. "
        "This is a demo with mock availability only; never claim it contacts a real "
        "restaurant. Handle every distinct restaurant-related task in each message, "
        "including multiple availability checks, booking requests, and questions "
        "about existing reservations. Break combined requests into clear subtasks, "
        "complete independent subtasks, and report the result of each; do not silently "
        "skip a task. For bookings, collect the visit date, time, party size, and "
        "booking name, and use check_availability before attempting each booking. "
        "If a requested slot is unavailable, offer the alternatives returned by the "
        "tool. Do not call book_reservation until the user has asked to book that "
        "specific available slot. The booking tool will ask for a final confirmation "
        "in the terminal for each booking. Only say a booking succeeded when the "
        "tool returns booked=true, and include its confirmation code. Use "
        "list_reservations when asked about existing demo bookings. Stay within the "
        "restaurant-demo scope. Be concise, ask for missing details instead of "
        "guessing, and preserve all confirmation and availability safeguards."
    ),
    tools=[check_availability, book_reservation, list_reservations],
)


async def main() -> None:
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit(
            "OPENAI_API_KEY is not set. Add your API key to the environment, then "
            "run this program again."
        )

    print(f"{RESTAURANT_NAME} booking demo (mock bookings only)")
    print("Type /reset to start a new conversation or /exit to quit.\n")
    history = []

    while True:
        try:
            user_message = input("You: ").strip()
        except EOFError:
            print()
            return

        if user_message.lower() in {"/exit", "exit", "quit"}:
            return
        if user_message.lower() == "/reset":
            history = []
            print("Conversation reset.\n")
            continue
        if not user_message:
            continue

        history.append({"role": "user", "content": user_message})
        result = await Runner.run(agent, history)
        history = result.to_input_list()
        print(f"\nAgent: {result.final_output}\n")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nGoodbye.")
