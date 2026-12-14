"""SQLite database layer and seed data for CityCare Clinic and Petal & Stem Florist."""

from __future__ import annotations

import json
import os
import random
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "bookings.db"


def get_db_path() -> str:
    return os.environ.get("BOOKING_DB_PATH", str(DEFAULT_DB_PATH))


@contextmanager
def get_connection():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


CLINIC_DOCTORS = [
    {
        "id": "dr-priya",
        "name": "Dr. Priya Sharma",
        "specialty": "General Medicine",
        "room": "Room 101",
        "working_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
        "slots": [
            "09:00", "09:30", "10:00", "10:30", "11:00", "11:30",
            "14:00", "14:30", "15:00", "15:30", "16:00", "16:30",
        ],
        "fee": "$60",
        "bio": "Primary care, preventive health checkups, fever & acute illness.",
    },
    {
        "id": "dr-arjun",
        "name": "Dr. Arjun Mehta",
        "specialty": "Cardiology",
        "room": "Room 204",
        "working_days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
        "slots": [
            "10:00", "10:30", "11:00", "11:30",
            "14:00", "14:30", "15:00", "15:30",
        ],
        "fee": "$120",
        "bio": "Heart health, blood pressure management, ECG consultations.",
    },
    {
        "id": "dr-elena",
        "name": "Dr. Elena Vance",
        "specialty": "Dermatology",
        "room": "Room 108",
        "working_days": ["Tue", "Wed", "Thu", "Fri", "Sat"],
        "slots": [
            "09:30", "10:00", "10:30", "11:00",
            "13:30", "14:00", "14:30", "15:00", "16:00", "16:30",
        ],
        "fee": "$95",
        "bio": "Skin care, acne & eczema treatment, allergy & mole screenings.",
    },
    {
        "id": "dr-marcus",
        "name": "Dr. Marcus Chen",
        "specialty": "Pediatrics",
        "room": "Room 105",
        "working_days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
        "slots": [
            "08:30", "09:00", "09:30", "10:00", "10:30", "11:00",
            "13:30", "14:00", "14:30", "15:00",
        ],
        "fee": "$75",
        "bio": "Child & adolescent care, immunizations, growth checkups.",
    },
    {
        "id": "dr-sarah",
        "name": "Dr. Sarah Jenkins",
        "specialty": "Orthopedics",
        "room": "Room 302",
        "working_days": ["Mon", "Wed", "Fri"],
        "slots": [
            "11:00", "11:30", "12:00",
            "15:00", "15:30", "16:00", "16:30", "17:00",
        ],
        "fee": "$110",
        "bio": "Joint pain, sports injuries, fracture follow-ups & physical therapy plans.",
    },
]

FLORIST_CATALOG = [
    {
        "id": "crimson-romance",
        "name": "Crimson Romance Bouquet",
        "category": "Roses",
        "price": "$65",
        "unit_price": 65,
        "description": "12 hand-tied long-stem red roses accented with ruscus & satin ribbon.",
        "occasions": ["Anniversary", "Romance", "Birthday"],
    },
    {
        "id": "sunlit-meadow",
        "name": "Sunlit Meadow Mix",
        "category": "Seasonal",
        "price": "$48",
        "unit_price": 48,
        "description": "Vibrant sunflowers, chamomile daisies, solidago, and fresh eucalyptus.",
        "occasions": ["Get Well", "Thank You", "Congratulations"],
    },
    {
        "id": "pastel-serenity",
        "name": "Pastel Serenity",
        "category": "Luxury",
        "price": "$78",
        "unit_price": 78,
        "description": "Soft pink peonies, white oriental lilies, and hydrangeas in a glass vase.",
        "occasions": ["Birthday", "Mother's Day", "New Baby"],
    },
    {
        "id": "orchid-elegance",
        "name": "Orchid Elegance",
        "category": "Plants",
        "price": "$85",
        "unit_price": 85,
        "description": "Double-stem white Phalaenopsis orchid potted in a minimalist ceramic planter.",
        "occasions": ["Housewarming", "Corporate", "Sympathy"],
    },
    {
        "id": "sympathy-wreath",
        "name": "White Grace Arrangement",
        "category": "Sympathy",
        "price": "$110",
        "unit_price": 110,
        "description": "Classic white roses, lilies, and baby's breath arranged with care.",
        "occasions": ["Sympathy", "Memorial"],
    },
]

DELIVERY_WINDOWS = [
    "Morning (9AM-12PM)",
    "Afternoon (12PM-4PM)",
    "Evening (4PM-7PM)",
    "Store Pickup",
]


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS doctors (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                specialty TEXT NOT NULL,
                room TEXT NOT NULL,
                working_days TEXT NOT NULL,
                slots TEXT NOT NULL,
                fee TEXT NOT NULL,
                bio TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_code TEXT UNIQUE NOT NULL,
                patient_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                doctor_id TEXT NOT NULL,
                doctor_name TEXT NOT NULL,
                specialty TEXT NOT NULL,
                appointment_date TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                visit_type TEXT NOT NULL DEFAULT 'In-Person',
                reason TEXT NOT NULL DEFAULT 'General Consultation',
                status TEXT NOT NULL DEFAULT 'confirmed',
                created_at TEXT NOT NULL,
                FOREIGN KEY (doctor_id) REFERENCES doctors(id)
            );

            CREATE TABLE IF NOT EXISTS flower_products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price TEXT NOT NULL,
                unit_price INTEGER NOT NULL,
                description TEXT NOT NULL,
                occasions TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS flower_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_code TEXT UNIQUE NOT NULL,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                product_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                total_price TEXT NOT NULL,
                delivery_date TEXT NOT NULL,
                delivery_window TEXT NOT NULL,
                recipient_name TEXT NOT NULL,
                delivery_address TEXT NOT NULL,
                card_message TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'confirmed',
                created_at TEXT NOT NULL,
                FOREIGN KEY (product_id) REFERENCES flower_products(id)
            );

            CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id TEXT NOT NULL,
                business_id TEXT NOT NULL,
                state_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (session_id, business_id)
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                business_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            """
        )

        # Seed doctors
        for doc in CLINIC_DOCTORS:
            conn.execute(
                """
                INSERT OR IGNORE INTO doctors (id, name, specialty, room, working_days, slots, fee, bio)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc["id"],
                    doc["name"],
                    doc["specialty"],
                    doc["room"],
                    json.dumps(doc["working_days"]),
                    json.dumps(doc["slots"]),
                    doc["fee"],
                    doc["bio"],
                ),
            )

        # Seed flower products
        for item in FLORIST_CATALOG:
            conn.execute(
                """
                INSERT OR IGNORE INTO flower_products (id, name, category, price, unit_price, description, occasions)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["id"],
                    item["name"],
                    item["category"],
                    item["price"],
                    item["unit_price"],
                    item["description"],
                    json.dumps(item["occasions"]),
                ),
            )

        # Seed sample appointments if empty
        existing_appts = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
        if existing_appts == 0:
            today = date.today()
            tomorrow = today + timedelta(days=1)
            # Pick valid working dates for sample bookings
            samples = [
                (
                    "CC-1001",
                    "Aarav Nair",
                    "555-0142",
                    "dr-priya",
                    "Dr. Priya Sharma",
                    "General Medicine",
                    today.isoformat(),
                    "10:30",
                    "In-Person",
                    "Annual health checkup",
                    "confirmed",
                ),
                (
                    "CC-1002",
                    "Maya Lin",
                    "555-0188",
                    "dr-elena",
                    "Dr. Elena Vance",
                    "Dermatology",
                    _next_working_day(tomorrow, ["Tue", "Wed", "Thu", "Fri", "Sat"]).isoformat(),
                    "14:00",
                    "Telehealth",
                    "Skin rash consultation",
                    "confirmed",
                ),
            ]
            now_iso = datetime.now().isoformat(timespec="seconds")
            for row in samples:
                conn.execute(
                    """
                    INSERT INTO appointments (
                        booking_code, patient_name, phone, doctor_id, doctor_name,
                        specialty, appointment_date, time_slot, visit_type, reason, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (*row, now_iso),
                )

        # Seed sample flower order if empty
        existing_orders = conn.execute("SELECT COUNT(*) FROM flower_orders").fetchone()[0]
        if existing_orders == 0:
            tomorrow_str = (date.today() + timedelta(days=1)).isoformat()
            conn.execute(
                """
                INSERT INTO flower_orders (
                    booking_code, customer_name, phone, product_id, product_name,
                    quantity, total_price, delivery_date, delivery_window,
                    recipient_name, delivery_address, card_message, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "PS-2001",
                    "Liam Carter",
                    "555-0193",
                    "crimson-romance",
                    "Crimson Romance Bouquet",
                    1,
                    "$65",
                    tomorrow_str,
                    "Morning (9AM-12PM)",
                    "Chloe Carter",
                    "42 Maple Grove Ave, Apt 3B",
                    "Happy Anniversary!",
                    "confirmed",
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )


def _next_working_day(start: date, working_days: list[str]) -> date:
    cur = start
    for _ in range(7):
        if cur.strftime("%a") in working_days:
            return cur
        cur += timedelta(days=1)
    return start


def list_doctors() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM doctors ORDER BY name").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["working_days"] = json.loads(d["working_days"])
            d["slots"] = json.loads(d["slots"])
            result.append(d)
        return result


def get_doctor(doctor_id: str) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM doctors WHERE id = ?", (doctor_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["working_days"] = json.loads(d["working_days"])
        d["slots"] = json.loads(d["slots"])
        return d


def get_available_slots(doctor_id: str, appointment_date: str) -> dict[str, Any]:
    doc = get_doctor(doctor_id)
    if not doc:
        return {"error": f"Doctor '{doctor_id}' not found.", "available_slots": []}

    target_date = datetime.strptime(appointment_date, "%Y-%m-%d").date()
    weekday = target_date.strftime("%a")
    if weekday not in doc["working_days"]:
        return {
            "doctor": doc,
            "date": appointment_date,
            "weekday": weekday,
            "is_working_day": False,
            "available_slots": [],
            "booked_slots": [],
            "message": f"{doc['name']} works on {', '.join(doc['working_days'])} (closed on {weekday}).",
        }

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT time_slot FROM appointments
            WHERE doctor_id = ? AND appointment_date = ? AND status != 'cancelled'
            """,
            (doctor_id, appointment_date),
        ).fetchall()
        booked = {r["time_slot"] for r in rows}

    available = [s for s in doc["slots"] if s not in booked]
    return {
        "doctor": doc,
        "date": appointment_date,
        "weekday": weekday,
        "is_working_day": True,
        "available_slots": available,
        "booked_slots": sorted(booked),
    }


def _generate_code(prefix: str, table: str) -> str:
    with get_connection() as conn:
        for _ in range(25):
            code = f"{prefix}-{random.randint(1000, 9999)}"
            exists = conn.execute(
                f"SELECT 1 FROM {table} WHERE booking_code = ?", (code,)
            ).fetchone()
            if not exists:
                return code
    return f"{prefix}-{int(datetime.now().timestamp()) % 100000}"


def create_appointment(
    patient_name: str,
    phone: str,
    doctor_id: str,
    appointment_date: str,
    time_slot: str,
    visit_type: str = "In-Person",
    reason: str = "General Consultation",
) -> dict[str, Any]:
    availability = get_available_slots(doctor_id, appointment_date)
    if "error" in availability:
        return {"ok": False, "error": availability["error"]}
    if not availability["is_working_day"]:
        return {"ok": False, "error": availability["message"], "available_slots": []}
    if time_slot not in availability["doctor"]["slots"]:
        return {
            "ok": False,
            "error": f"{time_slot} is not a standard clinic slot for {availability['doctor']['name']}.",
            "available_slots": availability["available_slots"],
        }
    if time_slot not in availability["available_slots"]:
        return {
            "ok": False,
            "error": f"The {time_slot} slot on {appointment_date} with {availability['doctor']['name']} is already booked.",
            "available_slots": availability["available_slots"],
        }

    doc = availability["doctor"]
    booking_code = _generate_code("CC", "appointments")
    created_at = datetime.now().isoformat(timespec="seconds")

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO appointments (
                booking_code, patient_name, phone, doctor_id, doctor_name,
                specialty, appointment_date, time_slot, visit_type, reason, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
            """,
            (
                booking_code,
                patient_name.strip(),
                phone.strip(),
                doc["id"],
                doc["name"],
                doc["specialty"],
                appointment_date,
                time_slot,
                visit_type,
                reason.strip() or "General Consultation",
                created_at,
            ),
        )
        row = conn.execute(
            "SELECT * FROM appointments WHERE booking_code = ?", (booking_code,)
        ).fetchone()
        return {"ok": True, "appointment": dict(row)}


def list_appointments(status: str | None = None, query: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM appointments WHERE 1=1"
    params: list[Any] = []
    if status and status != "all":
        sql += " AND status = ?"
        params.append(status)
    if query:
        like = f"%{query.strip()}%"
        sql += " AND (LOWER(booking_code) LIKE LOWER(?) OR LOWER(patient_name) LIKE LOWER(?) OR LOWER(doctor_name) LIKE LOWER(?))"
        params.extend([like, like, like])
    sql += " ORDER BY appointment_date ASC, time_slot ASC, id DESC"
    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def get_appointment_by_code(booking_code: str) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM appointments WHERE UPPER(booking_code) = UPPER(?)",
            (booking_code.strip(),),
        ).fetchone()
        return dict(row) if row else None


def cancel_appointment(booking_code: str) -> dict[str, Any]:
    appt = get_appointment_by_code(booking_code)
    if not appt:
        return {"ok": False, "error": f"No appointment found with code {booking_code}."}
    if appt["status"] == "cancelled":
        return {"ok": False, "error": f"Appointment {appt['booking_code']} is already cancelled."}
    with get_connection() as conn:
        conn.execute(
            "UPDATE appointments SET status = 'cancelled' WHERE booking_code = ?",
            (appt["booking_code"],),
        )
        updated = conn.execute(
            "SELECT * FROM appointments WHERE booking_code = ?", (appt["booking_code"],)
        ).fetchone()
        return {"ok": True, "appointment": dict(updated)}


def reschedule_appointment(
    booking_code: str, new_date: str, new_time_slot: str
) -> dict[str, Any]:
    appt = get_appointment_by_code(booking_code)
    if not appt:
        return {"ok": False, "error": f"No appointment found with code {booking_code}."}
    if appt["status"] == "cancelled":
        return {"ok": False, "error": f"Appointment {appt['booking_code']} is cancelled and cannot be rescheduled."}

    availability = get_available_slots(appt["doctor_id"], new_date)
    if not availability["is_working_day"]:
        return {"ok": False, "error": availability["message"], "available_slots": []}
    if new_time_slot not in availability["available_slots"]:
        return {
            "ok": False,
            "error": f"{new_time_slot} on {new_date} is unavailable for {appt['doctor_name']}.",
            "available_slots": availability["available_slots"],
        }

    with get_connection() as conn:
        conn.execute(
            """
            UPDATE appointments
            SET appointment_date = ?, time_slot = ?, status = 'confirmed'
            WHERE booking_code = ?
            """,
            (new_date, new_time_slot, appt["booking_code"]),
        )
        updated = conn.execute(
            "SELECT * FROM appointments WHERE booking_code = ?", (appt["booking_code"],)
        ).fetchone()
        return {"ok": True, "appointment": dict(updated)}


# --- Petal & Stem Florist helpers ---

def list_flower_products() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM flower_products ORDER BY unit_price ASC").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["occasions"] = json.loads(d["occasions"])
            result.append(d)
        return result


def get_flower_product(product_id: str) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM flower_products WHERE id = ?", (product_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["occasions"] = json.loads(d["occasions"])
        return d


def create_flower_order(
    customer_name: str,
    phone: str,
    product_id: str,
    delivery_date: str,
    delivery_window: str,
    recipient_name: str,
    delivery_address: str,
    quantity: int = 1,
    card_message: str = "",
) -> dict[str, Any]:
    product = get_flower_product(product_id)
    if not product:
        return {"ok": False, "error": f"Arrangement '{product_id}' not found."}
    qty = max(1, min(int(quantity), 25))
    total = f"${product['unit_price'] * qty}"
    booking_code = _generate_code("PS", "flower_orders")
    created_at = datetime.now().isoformat(timespec="seconds")

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO flower_orders (
                booking_code, customer_name, phone, product_id, product_name,
                quantity, total_price, delivery_date, delivery_window,
                recipient_name, delivery_address, card_message, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
            """,
            (
                booking_code,
                customer_name.strip(),
                phone.strip(),
                product["id"],
                product["name"],
                qty,
                total,
                delivery_date,
                delivery_window,
                recipient_name.strip(),
                delivery_address.strip(),
                card_message.strip(),
                created_at,
            ),
        )
        row = conn.execute(
            "SELECT * FROM flower_orders WHERE booking_code = ?", (booking_code,)
        ).fetchone()
        return {"ok": True, "order": dict(row)}


def list_flower_orders(status: str | None = None, query: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM flower_orders WHERE 1=1"
    params: list[Any] = []
    if status and status != "all":
        sql += " AND status = ?"
        params.append(status)
    if query:
        like = f"%{query.strip()}%"
        sql += " AND (LOWER(booking_code) LIKE LOWER(?) OR LOWER(customer_name) LIKE LOWER(?) OR LOWER(recipient_name) LIKE LOWER(?))"
        params.extend([like, like, like])
    sql += " ORDER BY delivery_date ASC, id DESC"
    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def get_flower_order_by_code(booking_code: str) -> dict[str, Any] | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM flower_orders WHERE UPPER(booking_code) = UPPER(?)",
            (booking_code.strip(),),
        ).fetchone()
        return dict(row) if row else None


def cancel_flower_order(booking_code: str) -> dict[str, Any]:
    order = get_flower_order_by_code(booking_code)
    if not order:
        return {"ok": False, "error": f"No flower order found with code {booking_code}."}
    if order["status"] == "cancelled":
        return {"ok": False, "error": f"Order {order['booking_code']} is already cancelled."}
    with get_connection() as conn:
        conn.execute(
            "UPDATE flower_orders SET status = 'cancelled' WHERE booking_code = ?",
            (order["booking_code"],),
        )
        updated = conn.execute(
            "SELECT * FROM flower_orders WHERE booking_code = ?", (order["booking_code"],)
        ).fetchone()
        return {"ok": True, "order": dict(updated)}


def reschedule_flower_order(
    booking_code: str, new_date: str, new_window: str
) -> dict[str, Any]:
    order = get_flower_order_by_code(booking_code)
    if not order:
        return {"ok": False, "error": f"No flower order found with code {booking_code}."}
    if order["status"] == "cancelled":
        return {"ok": False, "error": f"Order {order['booking_code']} is cancelled and cannot be updated."}
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE flower_orders
            SET delivery_date = ?, delivery_window = ?, status = 'confirmed'
            WHERE booking_code = ?
            """,
            (new_date, new_window, order["booking_code"]),
        )
        updated = conn.execute(
            "SELECT * FROM flower_orders WHERE booking_code = ?", (order["booking_code"],)
        ).fetchone()
        return {"ok": True, "order": dict(updated)}


# --- Chat session persistence ---

def load_session_state(session_id: str, business_id: str) -> dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT state_json FROM chat_sessions WHERE session_id = ? AND business_id = ?",
            (session_id, business_id),
        ).fetchone()
        if not row:
            return {"intent": None, "slots": {}}
        return json.loads(row["state_json"])


def save_session_state(session_id: str, business_id: str, state: dict[str, Any]) -> None:
    now_iso = datetime.now().isoformat(timespec="seconds")
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO chat_sessions (session_id, business_id, state_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(session_id, business_id) DO UPDATE SET
                state_json = excluded.state_json,
                updated_at = excluded.updated_at
            """,
            (session_id, business_id, json.dumps(state), now_iso),
        )


def append_chat_message(
    session_id: str,
    business_id: str,
    role: str,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now_iso = datetime.now().isoformat(timespec="seconds")
    meta_json = json.dumps(metadata or {})
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO chat_messages (session_id, business_id, role, content, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (session_id, business_id, role, content, meta_json, now_iso),
        )
        return {
            "id": cur.lastrowid,
            "session_id": session_id,
            "business_id": business_id,
            "role": role,
            "content": content,
            "metadata": metadata or {},
            "created_at": now_iso,
        }


def get_chat_messages(session_id: str, business_id: str) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, session_id, business_id, role, content, metadata_json, created_at
            FROM chat_messages
            WHERE session_id = ? AND business_id = ?
            ORDER BY id ASC
            """,
            (session_id, business_id),
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
            result.append(d)
        return result


def clear_chat_session(session_id: str, business_id: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM chat_sessions WHERE session_id = ? AND business_id = ?",
            (session_id, business_id),
        )
        conn.execute(
            "DELETE FROM chat_messages WHERE session_id = ? AND business_id = ?",
            (session_id, business_id),
        )
