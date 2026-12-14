"""Pydantic models (typed tool output) and the SQLite schema for the demo DB."""
from __future__ import annotations

from pydantic import BaseModel, Field

SCHEMA = """
CREATE TABLE IF NOT EXISTS patients (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL UNIQUE, email TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS services (
    code TEXT PRIMARY KEY, name TEXT NOT NULL, specialty TEXT NOT NULL,
    duration_min INTEGER NOT NULL, fee_cents INTEGER NOT NULL, aliases TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS doctors (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, specialty TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id TEXT NOT NULL REFERENCES doctors(id),
    date TEXT NOT NULL, time TEXT NOT NULL, is_booked INTEGER NOT NULL DEFAULT 0,
    UNIQUE (doctor_id, date, time)
);
CREATE TABLE IF NOT EXISTS appointments (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id),
    doctor_id TEXT NOT NULL REFERENCES doctors(id),
    slot_id INTEGER NOT NULL UNIQUE REFERENCES slots(id),
    service TEXT NOT NULL, date TEXT NOT NULL, time TEXT NOT NULL,
    status TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL UNIQUE, email TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, category TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    stock INTEGER NOT NULL CHECK (stock >= 0),
    description TEXT DEFAULT '', tags TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    product_id TEXT NOT NULL REFERENCES products(id),
    product_name TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_cents INTEGER NOT NULL, subtotal_cents INTEGER NOT NULL,
    delivery_fee_cents INTEGER NOT NULL, total_cents INTEGER NOT NULL,
    delivery_address TEXT NOT NULL, delivery_date TEXT NOT NULL,
    status TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


class Patient(BaseModel):
    id: str
    name: str
    phone: str
    email: str | None = None


class Customer(BaseModel):
    id: str
    name: str
    phone: str
    email: str | None = None


class Doctor(BaseModel):
    id: str
    name: str
    specialty: str


class Service(BaseModel):
    code: str
    name: str
    specialty: str
    duration_min: int
    fee: float = Field(description="USD")


class SlotInfo(BaseModel):
    slot_id: int
    doctor_id: str
    doctor_name: str
    date: str
    time: str


class Appointment(BaseModel):
    appointment_id: str
    status: str
    patient_id: str
    patient_name: str
    doctor_id: str
    doctor_name: str
    slot_id: int
    service: str
    service_name: str
    date: str
    time: str


class Product(BaseModel):
    product_id: str
    code: str
    name: str
    category: str
    unit_price: float = Field(description="USD")
    stock: int
    description: str = ""


class Order(BaseModel):
    order_id: str
    status: str
    customer_id: str
    customer_name: str
    product_id: str
    product_name: str
    quantity: int
    unit_price: float
    subtotal: float
    delivery_fee: float
    total: float
    delivery_address: str
    delivery_date: str
