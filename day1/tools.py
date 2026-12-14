# tools.py
# TOOLS = the agent's HANDS.
# The LLM (brain) cannot see real data on its own. It calls these functions
# to read real data (doctors, slots, stock) and to take real actions (book, cancel).

from datetime import date
from agents import function_tool

# ---------------- Fake data (no database, just dicts) ----------------

DOCTORS = {
    "Dr. Sharma": "Cardiology",
    "Dr. Mehta": "Dermatology",
    "Dr. Rao": "General Medicine",
}

# The same free slots for every date, to keep things simple.
DEFAULT_SLOTS = ["10:00", "11:00", "14:00", "16:00"]

# Slots that are already taken: {(doctor, date): [times]}
TAKEN_SLOTS = {}

APPOINTMENTS = {}  # booking_id -> details
next_clinic_id = 1001

ITEMS = {
    "Red Roses": {"price": 50, "stock": 20},
    "White Lilies": {"price": 70, "stock": 10},
    "Sunflowers": {"price": 40, "stock": 15},
    "Tulips": {"price": 60, "stock": 0},
    "Orchids": {"price": 120, "stock": 5},
}

ORDERS = {}  # order_id -> details
next_florist_id = 2001


# ---------------- Small helpers ----------------

def find_key(name, data):
    """Match a name case-insensitively (so 'dr. sharma' or 'Sharma' works)."""
    name = name.strip().lower()
    if not name:
        return None
    for key in data:
        if name in key.lower():
            return key
    return None


def check_date(date_str):
    """Return an error message if the date is invalid or in the past, else None."""
    try:
        d = date.fromisoformat(date_str)
    except ValueError:
        return f"'{date_str}' is not a valid date. Use YYYY-MM-DD."
    if d < date.today():
        return f"{date_str} is in the past. Today is {date.today()}."
    return None


def free_slots(doctor, date_str):
    taken = TAKEN_SLOTS.get((doctor, date_str), [])
    return [s for s in DEFAULT_SLOTS if s not in taken]


# ---------------- Clinic tools ----------------

@function_tool(strict_mode=False)  # no-argument tool: Groq rejects the strict schema
def list_doctors() -> str:
    """List all doctors at the clinic with their department."""
    return "\n".join(f"{doc} - {dept}" for doc, dept in DOCTORS.items())


@function_tool
def check_slots(doctor: str, date: str) -> str:
    """Get the free time slots for a doctor on a date.

    Args:
        doctor: Doctor's name, e.g. "Dr. Sharma".
        date: Date in YYYY-MM-DD format.
    """
    doc = find_key(doctor, DOCTORS)
    if not doc:
        return f"Unknown doctor '{doctor}'. Available: {', '.join(DOCTORS)}."
    error = check_date(date)
    if error:
        return error
    slots = free_slots(doc, date)
    if not slots:
        return f"{doc} has no free slots on {date}. Try another date."
    return f"Free slots for {doc} on {date}: {', '.join(slots)}"


@function_tool
def book_appointment(name: str, phone: str, doctor: str, date: str, time: str) -> str:
    """Book a doctor appointment. Only call this after the user has confirmed with 'yes'.

    Args:
        name: Patient's full name.
        phone: Patient's phone number.
        doctor: Doctor's name.
        date: Date in YYYY-MM-DD format.
        time: Time slot in HH:MM format, e.g. "10:00".
    """
    global next_clinic_id
    doc = find_key(doctor, DOCTORS)
    if not doc:
        return f"Unknown doctor '{doctor}'. Available: {', '.join(DOCTORS)}."
    error = check_date(date)
    if error:
        return error
    slots = free_slots(doc, date)
    if time not in slots:
        return f"The {time} slot is not free. Free slots: {', '.join(slots) or 'none'}."

    booking_id = f"CL-{next_clinic_id}"
    next_clinic_id += 1
    TAKEN_SLOTS.setdefault((doc, date), []).append(time)  # slot is no longer free
    APPOINTMENTS[booking_id] = {"name": name, "phone": phone, "doctor": doc, "date": date, "time": time}
    return f"Booked! Booking ID: {booking_id} ({doc}, {date} at {time})"


@function_tool
def cancel_appointment(booking_id: str) -> str:
    """Cancel an appointment by its booking ID (e.g. CL-1001).

    Args:
        booking_id: The booking ID given at booking time.
    """
    appt = APPOINTMENTS.pop(booking_id.strip().upper(), None)
    if not appt:
        return f"No appointment found with ID {booking_id}."
    TAKEN_SLOTS[(appt["doctor"], appt["date"])].remove(appt["time"])  # slot is free again
    return f"Appointment {booking_id} cancelled."


# ---------------- Florist tools ----------------

@function_tool(strict_mode=False)  # no-argument tool: Groq rejects the strict schema
def list_items() -> str:
    """List all flower items with their price and stock."""
    return "\n".join(
        f"{item} - Rs {info['price']} each, {info['stock']} in stock"
        for item, info in ITEMS.items()
    )


@function_tool
def check_stock(item: str, quantity: int) -> str:
    """Check if a quantity of a flower item is in stock.

    Args:
        item: Flower item name, e.g. "Red Roses".
        quantity: How many the customer wants.
    """
    key = find_key(item, ITEMS)
    if not key:
        return f"Unknown item '{item}'. Available: {', '.join(ITEMS)}."
    stock = ITEMS[key]["stock"]
    if quantity <= 0:
        return "Quantity must be at least 1."
    if quantity > stock:
        return f"Not available: only {stock} {key} in stock."
    total = quantity * ITEMS[key]["price"]
    return f"Available: {quantity} {key}, total Rs {total}."


@function_tool
def place_order(name: str, phone: str, item: str, quantity: int, date: str, address: str) -> str:
    """Place a flower order. Only call this after the user has confirmed with 'yes'.

    Args:
        name: Customer's full name.
        phone: Customer's phone number.
        item: Flower item name.
        quantity: Number of items.
        date: Delivery date in YYYY-MM-DD format.
        address: Delivery address.
    """
    global next_florist_id
    key = find_key(item, ITEMS)
    if not key:
        return f"Unknown item '{item}'. Available: {', '.join(ITEMS)}."
    error = check_date(date)
    if error:
        return error
    if quantity <= 0 or quantity > ITEMS[key]["stock"]:
        return f"Cannot order {quantity}: only {ITEMS[key]['stock']} {key} in stock."

    order_id = f"FL-{next_florist_id}"
    next_florist_id += 1
    ITEMS[key]["stock"] -= quantity  # order reduces stock
    ORDERS[order_id] = {"name": name, "phone": phone, "item": key, "quantity": quantity,
                        "date": date, "address": address}
    total = quantity * ITEMS[key]["price"]
    return f"Order placed! Order ID: {order_id} ({quantity} {key}, Rs {total}, delivery {date})"


@function_tool
def cancel_order(order_id: str) -> str:
    """Cancel a flower order by its order ID (e.g. FL-2001).

    Args:
        order_id: The order ID given at order time.
    """
    order = ORDERS.pop(order_id.strip().upper(), None)
    if not order:
        return f"No order found with ID {order_id}."
    ITEMS[order["item"]]["stock"] += order["quantity"]  # stock goes back
    return f"Order {order_id} cancelled."
