
import re
import secrets
from datetime import date, datetime, timedelta, timezone

from mcp.server.fastmcp import FastMCP


mcp = FastMCP(
    "Personal Booking Services",
    host="127.0.0.1",
    port=8001
)


# ==========================================
# 1. MOCK DATABASE
# ==========================================

hospitals = [
    {
        "id": 1,
        "name": "City Care Hospital",
        "city": "Mohali",
        "specializations": ["Cardiologist", "Dermatologist"]
    },
    {
        "id": 2,
        "name": "Green Valley Hospital",
        "city": "Chandigarh",
        "specializations": ["Cardiologist", "Neurologist"]
    }
]

doctors = [
    {
        "id": 101,
        "name": "Dr. Rahul Sharma",
        "hospital_id": 1,
        "specialization": "Cardiologist"
    },
    {
        "id": 102,
        "name": "Dr. Neha Verma",
        "hospital_id": 1,
        "specialization": "Dermatologist"
    },
    {
        "id": 103,
        "name": "Dr. Amit Singh",
        "hospital_id": 2,
        "specialization": "Cardiologist"
    },
    {
        "id": 104,
        "name": "Dr. Priya Kapoor",
        "hospital_id": 2,
        "specialization": "Neurologist"
    }
]

available_slots = ["10:00", "11:00", "12:00", "14:00", "15:00"]

appointments = {}

florists = [
    {"id": 1, "name": "Bloom Flowers", "city": "Mohali"},
    {"id": 2, "name": "Rose Garden", "city": "Chandigarh"}
]

bouquets = [
    {
        "id": 201,
        "florist_id": 1,
        "name": "Red Rose Bouquet",
        "price": 999,
        "stock": 10
    },
    {
        "id": 202,
        "florist_id": 1,
        "name": "Mixed Flower Bouquet",
        "price": 799,
        "stock": 5
    },
    {
        "id": 203,
        "florist_id": 2,
        "name": "Premium Rose Bouquet",
        "price": 1499,
        "stock": 8
    }
]

orders = {}

# Temporary transaction confirmations
pending_confirmations = {}

CONFIRMATION_EXPIRY_MINUTES = 5
DELIVERY_CHARGE = 50
MAX_QUANTITY = 20


# ==========================================
# 2. COMMON GUARDRAILS
# ==========================================

def validate_text(value, field, max_length=120):

    if not isinstance(value, str):
        raise ValueError(f"{field} must be text.")

    value = value.strip()

    if not value:
        raise ValueError(f"{field} is required.")

    if len(value) > max_length:
        raise ValueError(f"{field} is too long.")

    if any(ord(char) < 32 for char in value):
        raise ValueError(f"{field} contains invalid characters.")

    return value


def validate_phone(phone):

    phone = validate_text(phone, "Phone number", 20)

    if not re.fullmatch(r"\+?[0-9]{10,15}", phone):
        raise ValueError("Invalid phone number.")

    return phone


def validate_date(value, field):

    if not isinstance(value, str):
        raise ValueError(f"{field} must use YYYY-MM-DD format.")

    try:
        requested_date = date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"Invalid {field}. Use YYYY-MM-DD.")

    if requested_date < date.today():
        raise ValueError(f"{field} cannot be in the past.")

    return requested_date


def validate_quantity(quantity):

    if isinstance(quantity, bool) or not isinstance(quantity, int):
        raise ValueError("Quantity must be an integer.")

    if quantity < 1 or quantity > MAX_QUANTITY:
        raise ValueError(
            f"Quantity must be between 1 and {MAX_QUANTITY}."
        )

    return quantity


def get_doctor(doctor_id):

    doctor = next(
        (d for d in doctors if d["id"] == doctor_id),
        None
    )

    if not doctor:
        raise ValueError("Doctor not found.")

    return doctor


def get_bouquet(bouquet_id):

    bouquet = next(
        (b for b in bouquets if b["id"] == bouquet_id),
        None
    )

    if not bouquet:
        raise ValueError("Bouquet not found.")

    return bouquet


def generate_confirmation_token(transaction_type, data):

    token = secrets.token_urlsafe(24)

    pending_confirmations[token] = {
        "type": transaction_type,
        "data": data,
        "expires_at": datetime.now(timezone.utc)
        + timedelta(minutes=CONFIRMATION_EXPIRY_MINUTES)
    }

    return token


def consume_confirmation_token(token, transaction_type):

    if not isinstance(token, str) or not token.strip():
        raise ValueError("Confirmation token is required.")

    confirmation = pending_confirmations.get(token)

    if not confirmation:
        raise ValueError(
            "Invalid or already used confirmation token."
        )

    if confirmation["type"] != transaction_type:
        raise ValueError("Incorrect transaction confirmation token.")

    if datetime.now(timezone.utc) >= confirmation["expires_at"]:

        del pending_confirmations[token]

        raise ValueError(
            "Confirmation expired. Please prepare the transaction again."
        )

    # One-time token
    del pending_confirmations[token]

    return confirmation["data"]


# ==========================================
# 3. HOSPITAL TOOLS
# ==========================================

@mcp.tool()
def search_hospitals(city: str, specialization: str):
    """Search hospitals by city and specialization."""

    city = validate_text(city, "City", 80)
    specialization = validate_text(
        specialization, "Specialization", 80
    )

    return [
        hospital for hospital in hospitals
        if hospital["city"].lower() == city.lower()
        and specialization.lower() in [
            s.lower() for s in hospital["specializations"]
        ]
    ]


@mcp.tool()
def search_doctors(hospital_id: int, specialization: str):
    """Search doctors by hospital and specialization."""

    specialization = validate_text(
        specialization, "Specialization", 80
    )

    if not any(h["id"] == hospital_id for h in hospitals):
        raise ValueError("Hospital not found.")

    return [
        doctor for doctor in doctors
        if doctor["hospital_id"] == hospital_id
        and doctor["specialization"].lower() == specialization.lower()
    ]


def get_available_slots(doctor_id, appointment_date):

    booked_slots = [
        a["appointment_time"]
        for a in appointments.values()
        if a["doctor_id"] == doctor_id
        and a["appointment_date"] == appointment_date
        and a["status"] == "confirmed"
    ]

    pending_slots = [
        p["data"]["appointment_time"]
        for p in pending_confirmations.values()
        if p["type"] == "appointment"
        and p["expires_at"] > datetime.now(timezone.utc)
        and p["data"]["doctor_id"] == doctor_id
        and p["data"]["appointment_date"] == appointment_date
    ]

    return [
        slot for slot in available_slots
        if slot not in booked_slots
        and slot not in pending_slots
    ]


@mcp.tool()
def check_doctor_availability(
    doctor_id: int,
    appointment_date: str
):
    """Check available slots for a doctor."""

    doctor = get_doctor(doctor_id)

    validate_date(appointment_date, "Appointment date")

    return {
        "doctor": doctor["name"],
        "date": appointment_date,
        "available_slots": get_available_slots(
            doctor_id, appointment_date
        )
    }


@mcp.tool()
def prepare_appointment(
    doctor_id: int,
    appointment_date: str,
    appointment_time: str,
    patient_name: str,
    patient_phone: str
):
    """
    Prepare appointment details.
    Does not confirm or book the appointment.
    """

    doctor = get_doctor(doctor_id)

    validate_date(appointment_date, "Appointment date")

    patient_name = validate_text(
        patient_name, "Patient name", 100
    )

    patient_phone = validate_phone(patient_phone)

    if appointment_time not in available_slots:
        raise ValueError("Invalid appointment time.")

    if appointment_time not in get_available_slots(
        doctor_id, appointment_date
    ):
        raise ValueError("Appointment slot is unavailable.")

    data = {
        "doctor_id": doctor_id,
        "doctor_name": doctor["name"],
        "hospital_id": doctor["hospital_id"],
        "appointment_date": appointment_date,
        "appointment_time": appointment_time,
        "patient_name": patient_name,
        "patient_phone": patient_phone
    }

    token = generate_confirmation_token(
        "appointment", data
    )

    return {
        "success": True,
        "status": "pending_confirmation",
        "confirmation_token": token,
        "expires_in_minutes": CONFIRMATION_EXPIRY_MINUTES,
        "appointment_summary": data,
        "message": "Ask the user for explicit confirmation before confirming."
    }


@mcp.tool()
def confirm_appointment(confirmation_token: str):
    """Confirm a previously prepared appointment."""

    data = consume_confirmation_token(
        confirmation_token, "appointment"
    )

    # Recheck availability before booking
    if data["appointment_time"] not in get_available_slots(
        data["doctor_id"], data["appointment_date"]
    ):
        raise ValueError("Appointment slot is no longer available.")

    appointment_id = secrets.token_hex(4).upper()

    appointment = {
        "appointment_id": appointment_id,
        **data,
        "status": "confirmed"
    }

    appointments[appointment_id] = appointment

    return {
        "success": True,
        "message": "Appointment booked successfully.",
        "appointment": appointment
    }


@mcp.tool()
def get_appointment_details(appointment_id: str):
    """Get appointment details."""

    appointment_id = validate_text(
        appointment_id, "Appointment ID", 30
    )

    appointment = appointments.get(appointment_id)

    if not appointment:
        return {
            "success": False,
            "message": "Appointment not found."
        }

    return appointment


# ==========================================
# 4. FLORIST TOOLS
# ==========================================

@mcp.tool()
def search_florists(city: str):
    """Search florists by city."""

    city = validate_text(city, "City", 80)

    return [
        florist for florist in florists
        if florist["city"].lower() == city.lower()
    ]


@mcp.tool()
def get_flower_catalog(florist_id: int):
    """Get available bouquets from a florist."""

    if not any(f["id"] == florist_id for f in florists):
        raise ValueError("Florist not found.")

    return [
        {
            "id": b["id"],
            "name": b["name"],
            "price": b["price"],
            "stock": b["stock"]
        }
        for b in bouquets
        if b["florist_id"] == florist_id and b["stock"] > 0
    ]


@mcp.tool()
def check_flower_availability(
    bouquet_id: int,
    quantity: int
):
    """Check bouquet stock."""

    quantity = validate_quantity(quantity)
    bouquet = get_bouquet(bouquet_id)

    return {
        "bouquet": bouquet["name"],
        "requested_quantity": quantity,
        "available_stock": bouquet["stock"],
        "available": bouquet["stock"] >= quantity
    }


@mcp.tool()
def calculate_order_total(
    bouquet_id: int,
    quantity: int
):
    """Calculate order total."""

    quantity = validate_quantity(quantity)
    bouquet = get_bouquet(bouquet_id)

    if bouquet["stock"] < quantity:
        raise ValueError("Insufficient stock.")

    subtotal = bouquet["price"] * quantity

    return {
        "bouquet": bouquet["name"],
        "unit_price": bouquet["price"],
        "quantity": quantity,
        "subtotal": subtotal,
        "delivery_charge": DELIVERY_CHARGE,
        "total": subtotal + DELIVERY_CHARGE
    }


@mcp.tool()
def prepare_flower_order(
    bouquet_id: int,
    quantity: int,
    customer_name: str,
    customer_phone: str,
    delivery_address: str,
    delivery_date: str
):
    """
    Prepare flower order.
    Does not place the order.
    """

    quantity = validate_quantity(quantity)
    bouquet = get_bouquet(bouquet_id)

    customer_name = validate_text(
        customer_name, "Customer name", 100
    )

    customer_phone = validate_phone(customer_phone)

    delivery_address = validate_text(
        delivery_address, "Delivery address", 300
    )

    validate_date(delivery_date, "Delivery date")

    if bouquet["stock"] < quantity:
        raise ValueError("Insufficient bouquet stock.")

    subtotal = bouquet["price"] * quantity

    data = {
        "bouquet_id": bouquet_id,
        "bouquet_name": bouquet["name"],
        "quantity": quantity,
        "customer_name": customer_name,
        "customer_phone": customer_phone,
        "delivery_address": delivery_address,
        "delivery_date": delivery_date,
        "subtotal": subtotal,
        "delivery_charge": DELIVERY_CHARGE,
        "total": subtotal + DELIVERY_CHARGE
    }

    token = generate_confirmation_token(
        "flower_order", data
    )

    return {
        "success": True,
        "status": "pending_confirmation",
        "confirmation_token": token,
        "expires_in_minutes": CONFIRMATION_EXPIRY_MINUTES,
        "order_summary": data,
        "message": "Ask the user for explicit confirmation before placing the order."
    }


@mcp.tool()
def confirm_flower_order(confirmation_token: str):
    """Place a previously prepared flower order."""

    data = consume_confirmation_token(
        confirmation_token, "flower_order"
    )

    bouquet = get_bouquet(data["bouquet_id"])

    # Recheck stock before placing order
    if bouquet["stock"] < data["quantity"]:
        raise ValueError("Stock changed. Insufficient quantity.")

    order_id = secrets.token_hex(4).upper()

    # Update stock only after validation
    bouquet["stock"] -= data["quantity"]

    order = {
        "order_id": order_id,
        **data,
        "status": "confirmed"
    }

    orders[order_id] = order

    return {
        "success": True,
        "message": "Flower order placed successfully.",
        "order": order
    }


@mcp.tool()
def get_order_details(order_id: str):
    """Get flower order details."""

    order_id = validate_text(order_id, "Order ID", 30)

    order = orders.get(order_id)

    if not order:
        return {
            "success": False,
            "message": "Order not found."
        }

    return order


# ==========================================
# 5. START SERVER
# ==========================================

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
