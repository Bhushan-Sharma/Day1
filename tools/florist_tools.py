"""Florist tools (mock backend on SQLite). Same contract as the clinic tools."""
from __future__ import annotations

import re
import sqlite3
from datetime import date as _date

from langchain_core.tools import tool
from pydantic import BaseModel, Field, field_validator

import config
from database import db
from parsing import normalize_phone
from tools.base import (
    CONFLICT, INVALID_INPUT, NOT_FOUND, UNAVAILABLE, VALIDATION_FAILED,
    fail, faults, guarded, ok,
)

DELIVERY_FEE_CENTS = 500
FREE_DELIVERY_THRESHOLD_CENTS = 10_000
MAX_QUANTITY = 500
_STOPWORDS = {"a", "an", "the", "some", "of", "any", "fresh", "stems", "stem", "pieces", "piece", "bunch", "bunches"}


# ----------------------------------------------------------------- schemas
class SearchArgs(BaseModel):
    query: str | None = Field(None, description="Free text such as 'red roses'. Empty = whole catalogue")
    category: str | None = None
    limit: int = Field(10, ge=1, le=50)


class AvailabilityArgs(BaseModel):
    product_id: str
    quantity: int = Field(gt=0, le=MAX_QUANTITY)


class CustomerLookup(BaseModel):
    customer_id: str | None = None
    phone: str | None = None

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v is None:
            return v
        n = normalize_phone(v)
        if not n:
            raise ValueError("invalid phone number")
        return n


class RegisterCustomer(BaseModel):
    name: str = Field(min_length=2)
    phone: str
    email: str | None = None

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        n = normalize_phone(v)
        if not n:
            raise ValueError("invalid phone number")
        return n


class TotalArgs(BaseModel):
    product_id: str
    quantity: int = Field(gt=0, le=MAX_QUANTITY)


class PlaceOrderArgs(BaseModel):
    customer_id: str
    product_id: str
    quantity: int = Field(gt=0, le=MAX_QUANTITY)
    delivery_address: str = Field(min_length=5)
    delivery_date: str = Field(description="YYYY-MM-DD")
    expected_total: float = Field(ge=0, description="Total (USD) the customer agreed to")
    idempotency_key: str = Field(min_length=8)


class ValidateOrderArgs(BaseModel):
    order_id: str | None = None
    idempotency_key: str | None = None
    expected_customer_id: str | None = None
    expected_product_id: str | None = None
    expected_quantity: int | None = None
    expected_total: float | None = None


# ----------------------------------------------------------------- helpers
def _stem(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def _tokens(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z]+", text.lower().replace("_", " ")) if w not in _STOPWORDS}


def _product_dict(row: sqlite3.Row) -> dict:
    return {
        "product_id": row["id"], "code": row["code"], "name": row["name"], "category": row["category"],
        "unit_price": row["price_cents"] / 100, "stock": row["stock"], "description": row["description"],
    }


def _totals(price_cents: int, qty: int) -> dict:
    subtotal = price_cents * qty
    fee = 0 if subtotal >= FREE_DELIVERY_THRESHOLD_CENTS else DELIVERY_FEE_CENTS
    return {
        "unit_price_cents": price_cents, "subtotal_cents": subtotal,
        "delivery_fee_cents": fee, "total_cents": subtotal + fee,
    }


def _totals_view(t: dict) -> dict:
    return {
        "unit_price": t["unit_price_cents"] / 100, "subtotal": t["subtotal_cents"] / 100,
        "delivery_fee": t["delivery_fee_cents"] / 100, "total": t["total_cents"] / 100,
        "currency": "USD",
    }


def _order_record(conn: sqlite3.Connection, where: str, params: tuple) -> dict | None:
    row = conn.execute(
        f"SELECT o.*, c.name AS customer_name FROM orders o JOIN customers c ON c.id = o.customer_id WHERE {where}",
        params,
    ).fetchone()
    if not row:
        return None
    return {
        "order_id": row["id"], "status": row["status"],
        "customer_id": row["customer_id"], "customer_name": row["customer_name"],
        "product_id": row["product_id"], "product_name": row["product_name"], "quantity": row["quantity"],
        "unit_price": row["unit_price_cents"] / 100, "subtotal": row["subtotal_cents"] / 100,
        "delivery_fee": row["delivery_fee_cents"] / 100, "total": row["total_cents"] / 100,
        "delivery_address": row["delivery_address"], "delivery_date": row["delivery_date"],
    }


# ------------------------------------------------------------------- tools
@tool("search_products", args_schema=SearchArgs)
@guarded("search_products")
def search_products(query: str | None = None, category: str | None = None, limit: int = 10) -> dict:
    """Search the flower catalogue by free text (name, colour, type). Empty query lists everything."""
    with db.connection() as conn:
        rows = conn.execute("SELECT * FROM products ORDER BY id").fetchall()
    q_tokens = _tokens(query or "")
    matches = []
    for r in rows:
        if category and r["category"] != category:
            continue
        hay = _tokens(f"{r['name']} {r['code']} {r['category']} {r['tags']}")
        if q_tokens <= hay:
            matches.append(r)
    products = [_product_dict(r) for r in matches[:limit]]
    exact = None
    norm = " ".join(sorted(q_tokens))
    for r in matches:
        if norm and norm in (" ".join(sorted(_tokens(r["name"]))), " ".join(sorted(_tokens(r["code"])))):
            exact = r["id"]
    return ok(products=products, count=len(products), exact_match_id=exact, query=query)


@tool("check_product_availability", args_schema=AvailabilityArgs)
@guarded("check_product_availability")
def check_product_availability(product_id: str, quantity: int) -> dict:
    """Check whether `quantity` units of a product are in stock."""
    with db.connection() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return fail(NOT_FOUND, "Unknown product.", field="product_id")
    return ok(available=row["stock"] >= quantity, stock=row["stock"], requested=quantity, product_name=row["name"])


@tool("get_customer_details", args_schema=CustomerLookup)
@guarded("get_customer_details")
def get_customer_details(customer_id: str | None = None, phone: str | None = None) -> dict:
    """Look up a customer by id or phone number."""
    if not customer_id and not phone:
        return fail(INVALID_INPUT, "Provide a customer id or phone number.", field="phone")
    with db.connection() as conn:
        row = (
            conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
            if customer_id
            else conn.execute("SELECT * FROM customers WHERE phone = ?", (phone,)).fetchone()
        )
    if not row:
        return fail(NOT_FOUND, "No matching customer record.")
    return ok(customer={k: row[k] for k in ("id", "name", "phone", "email")})


@tool("register_customer", args_schema=RegisterCustomer)
@guarded("register_customer")
def register_customer(name: str, phone: str, email: str | None = None) -> dict:
    """Register a new customer (returns the existing record if the phone is already known)."""
    with db.connection() as conn:
        row = conn.execute("SELECT * FROM customers WHERE phone = ?", (phone,)).fetchone()
        if not row:
            cid = db.new_id("C")
            conn.execute("INSERT INTO customers (id,name,phone,email) VALUES (?,?,?,?)", (cid, name, phone, email))
            row = conn.execute("SELECT * FROM customers WHERE id = ?", (cid,)).fetchone()
    return ok(customer={k: row[k] for k in ("id", "name", "phone", "email")})


@tool("calculate_order_total", args_schema=TotalArgs)
@guarded("calculate_order_total")
def calculate_order_total(product_id: str, quantity: int) -> dict:
    """Price an order: unit price x quantity plus delivery fee (free over $100)."""
    with db.connection() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return fail(NOT_FOUND, "Unknown product.", field="product_id")
    return ok(**_totals_view(_totals(row["price_cents"], quantity)))


@tool("place_order", args_schema=PlaceOrderArgs)
@guarded("place_order")
def place_order(
    customer_id: str, product_id: str, quantity: int, delivery_address: str,
    delivery_date: str, expected_total: float, idempotency_key: str,
) -> dict:
    """Place an order and reserve stock. Idempotent: the same idempotency_key never creates a second order."""
    try:
        d = _date.fromisoformat(delivery_date)
    except ValueError:
        return fail(INVALID_INPUT, f"'{delivery_date}' is not a valid date.", field="delivery_date")
    duplicate = False
    try:
        with db.connection() as conn:
            existing = _order_record(conn, "o.idempotency_key = ?", (idempotency_key,))
            if existing:
                duplicate, record = True, existing
            else:
                if d < config.today():
                    return fail(INVALID_INPUT, "Delivery date is in the past.", field="delivery_date")
                if not conn.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
                    return fail(INVALID_INPUT, "Unknown customer.", field="customer_id")
                prod = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
                if not prod:
                    return fail(INVALID_INPUT, "Unknown product.", field="product_id")
                t = _totals(prod["price_cents"], quantity)
                if t["total_cents"] != round(expected_total * 100):
                    return fail(CONFLICT, "The price changed since you confirmed.", field="expected_total",
                                current_total=t["total_cents"] / 100)
                reserved = conn.execute(
                    "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
                    (quantity, product_id, quantity),
                ).rowcount
                if reserved == 0:
                    return fail(UNAVAILABLE, f"Only {prod['stock']} in stock.", field="quantity", stock=prod["stock"])
                oid = db.new_id("ORD")
                conn.execute(
                    """INSERT INTO orders (id, customer_id, product_id, product_name, quantity, unit_price_cents,
                       subtotal_cents, delivery_fee_cents, total_cents, delivery_address, delivery_date, status,
                       idempotency_key) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (oid, customer_id, product_id, prod["name"], quantity, t["unit_price_cents"],
                     t["subtotal_cents"], t["delivery_fee_cents"], t["total_cents"], delivery_address,
                     delivery_date, "confirmed", idempotency_key),
                )
                record = _order_record(conn, "o.id = ?", (oid,))
    except sqlite3.IntegrityError:
        with db.connection() as conn:
            record = _order_record(conn, "o.idempotency_key = ?", (idempotency_key,))
        if not record:
            raise
        duplicate = True
    faults.check("place_order", "after_commit")
    return ok(order=record, duplicate=duplicate)


@tool("validate_order", args_schema=ValidateOrderArgs)
@guarded("validate_order")
def validate_order(
    order_id: str | None = None, idempotency_key: str | None = None,
    expected_customer_id: str | None = None, expected_product_id: str | None = None,
    expected_quantity: int | None = None, expected_total: float | None = None,
) -> dict:
    """Independently re-read the database and verify an order exists, is confirmed and matches what was agreed."""
    if not order_id and not idempotency_key:
        return fail(INVALID_INPUT, "Provide an order id or idempotency key.")
    with db.connection() as conn:
        record = (
            _order_record(conn, "o.id = ?", (order_id,)) if order_id
            else _order_record(conn, "o.idempotency_key = ?", (idempotency_key,))
        )
    if not record:
        return fail(NOT_FOUND, "No such order in the database.")
    problems = []
    if record["status"] != "confirmed":
        problems.append(f"status is '{record['status']}'")
    if expected_customer_id and record["customer_id"] != expected_customer_id:
        problems.append("customer does not match")
    if expected_product_id and record["product_id"] != expected_product_id:
        problems.append("product does not match")
    if expected_quantity is not None and record["quantity"] != expected_quantity:
        problems.append("quantity does not match")
    if expected_total is not None and round(record["total"] * 100) != round(expected_total * 100):
        problems.append("total does not match")
    if problems:
        return fail(VALIDATION_FAILED, "Order verification failed: " + "; ".join(problems),
                    problems=problems, order_id=record["order_id"])
    return ok(valid=True, order=record)


FLORIST_TOOLS = [
    search_products, check_product_availability, get_customer_details, register_customer,
    calculate_order_total, place_order, validate_order,
]
