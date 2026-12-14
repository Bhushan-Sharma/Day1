"""Clinic tools (mock backend on SQLite).

Each tool is a LangChain ``StructuredTool`` with a Pydantic argument schema, so a
real clinic API can replace the bodies later without touching the agent.
"""
from __future__ import annotations

import sqlite3
from datetime import date as _date, timedelta

from langchain_core.tools import tool
from pydantic import BaseModel, Field, field_validator

import config
from database import db
from parsing import normalize_phone
from tools.base import (
    CONFLICT, INVALID_INPUT, NOT_FOUND, VALIDATION_FAILED,
    fail, faults, guarded, ok,
)


# ----------------------------------------------------------------- schemas
class PatientLookup(BaseModel):
    patient_id: str | None = Field(None, description="Patient id such as P001")
    phone: str | None = Field(None, description="Patient phone number")

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v is None:
            return v
        n = normalize_phone(v)
        if not n:
            raise ValueError("invalid phone number")
        return n


class RegisterPatient(BaseModel):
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


class DoctorQuery(BaseModel):
    service: str = Field(description="Service code, e.g. dental_cleaning")
    date: str | None = Field(None, description="Optional YYYY-MM-DD; only doctors with free slots")


class SlotQuery(BaseModel):
    service: str
    date: str = Field(description="First day to search, YYYY-MM-DD")
    days_ahead: int = Field(0, ge=0, le=db.SLOT_HORIZON_DAYS, description="Also search this many following days")
    doctor_id: str | None = None


class BookArgs(BaseModel):
    patient_id: str
    slot_id: int
    service: str
    idempotency_key: str = Field(min_length=8, description="Same key => same booking, never a duplicate")


class ValidateArgs(BaseModel):
    appointment_id: str | None = None
    idempotency_key: str | None = None
    expected_patient_id: str | None = None
    expected_slot_id: int | None = None


# ----------------------------------------------------------------- helpers
def _service(conn: sqlite3.Connection, code: str):
    return conn.execute("SELECT * FROM services WHERE code = ?", (code,)).fetchone()


def _bad_service(conn: sqlite3.Connection, code: str) -> dict:
    valid = [r["code"] for r in conn.execute("SELECT code FROM services ORDER BY code")]
    return fail(INVALID_INPUT, f"'{code}' is not a service we offer.", field="service", valid_values=valid)


def _bad_date(value: str) -> dict | None:
    try:
        d = _date.fromisoformat(value)
    except ValueError:
        return fail(INVALID_INPUT, f"'{value}' is not a valid date (use YYYY-MM-DD).", field="date")
    if d < config.today():
        return fail(INVALID_INPUT, f"{value} is in the past.", field="date")
    return None


def _appointment_record(conn: sqlite3.Connection, where: str, params: tuple) -> dict | None:
    row = conn.execute(
        f"""SELECT a.*, p.name AS patient_name, d.name AS doctor_name, s.name AS service_name
            FROM appointments a
            JOIN patients p ON p.id = a.patient_id
            JOIN doctors d ON d.id = a.doctor_id
            JOIN services s ON s.code = a.service
            WHERE {where}""",
        params,
    ).fetchone()
    if not row:
        return None
    return {
        "appointment_id": row["id"], "status": row["status"],
        "patient_id": row["patient_id"], "patient_name": row["patient_name"],
        "doctor_id": row["doctor_id"], "doctor_name": row["doctor_name"],
        "slot_id": row["slot_id"], "service": row["service"], "service_name": row["service_name"],
        "date": row["date"], "time": row["time"],
    }


# ------------------------------------------------------------------- tools
@tool("get_patient_details", args_schema=PatientLookup)
@guarded("get_patient_details")
def get_patient_details(patient_id: str | None = None, phone: str | None = None) -> dict:
    """Look up a patient by id or phone number."""
    if not patient_id and not phone:
        return fail(INVALID_INPUT, "Provide a patient id or phone number.", field="phone")
    with db.connection() as conn:
        row = (
            conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
            if patient_id
            else conn.execute("SELECT * FROM patients WHERE phone = ?", (phone,)).fetchone()
        )
    if not row:
        return fail(NOT_FOUND, "No matching patient record.")
    return ok(patient={k: row[k] for k in ("id", "name", "phone", "email")})


@tool("register_patient", args_schema=RegisterPatient)
@guarded("register_patient")
def register_patient(name: str, phone: str, email: str | None = None) -> dict:
    """Register a new patient (returns the existing record if the phone is already known)."""
    with db.connection() as conn:
        row = conn.execute("SELECT * FROM patients WHERE phone = ?", (phone,)).fetchone()
        if not row:
            pid = db.new_id("P")
            conn.execute("INSERT INTO patients (id,name,phone,email) VALUES (?,?,?,?)", (pid, name, phone, email))
            row = conn.execute("SELECT * FROM patients WHERE id = ?", (pid,)).fetchone()
    return ok(patient={k: row[k] for k in ("id", "name", "phone", "email")})


@tool("get_available_doctors", args_schema=DoctorQuery)
@guarded("get_available_doctors")
def get_available_doctors(service: str, date: str | None = None) -> dict:
    """List doctors who provide a service (optionally only those with free slots on a date)."""
    with db.connection() as conn:
        svc = _service(conn, service)
        if not svc:
            return _bad_service(conn, service)
        if date and (err := _bad_date(date)):
            return err
        if date:
            rows = conn.execute(
                """SELECT DISTINCT d.* FROM doctors d JOIN slots s ON s.doctor_id = d.id
                   WHERE d.specialty = ? AND s.date = ? AND s.is_booked = 0 ORDER BY d.id""",
                (svc["specialty"], date),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM doctors WHERE specialty = ? ORDER BY id", (svc["specialty"],)).fetchall()
    if not rows:
        return fail(NOT_FOUND, "No doctors are available for that service.", field="service")
    return ok(doctors=[{"id": r["id"], "name": r["name"], "specialty": r["specialty"]} for r in rows])


@tool("get_available_slots", args_schema=SlotQuery)
@guarded("get_available_slots")
def get_available_slots(service: str, date: str, days_ahead: int = 0, doctor_id: str | None = None) -> dict:
    """Return free appointment slots for a service from `date` through `date + days_ahead`."""
    if err := _bad_date(date):
        return err
    db.ensure_slots()
    end = _date.fromisoformat(date) + timedelta(days=days_ahead)
    with db.connection() as conn:
        svc = _service(conn, service)
        if not svc:
            return _bad_service(conn, service)
        sql = """SELECT s.id AS slot_id, d.id AS doctor_id, d.name AS doctor_name, s.date, s.time
                 FROM slots s JOIN doctors d ON d.id = s.doctor_id
                 WHERE d.specialty = ? AND s.is_booked = 0 AND s.date BETWEEN ? AND ?"""
        params: list = [svc["specialty"], date, end.isoformat()]
        if doctor_id:
            sql += " AND d.id = ?"
            params.append(doctor_id)
        rows = conn.execute(sql + " ORDER BY s.date, s.time, d.id LIMIT 300", params).fetchall()
    return ok(slots=[dict(r) for r in rows], count=len(rows))


@tool("book_appointment", args_schema=BookArgs)
@guarded("book_appointment")
def book_appointment(patient_id: str, slot_id: int, service: str, idempotency_key: str) -> dict:
    """Book an appointment. Idempotent: the same idempotency_key never creates a second booking."""
    duplicate = False
    try:
        with db.connection() as conn:
            existing = _appointment_record(conn, "a.idempotency_key = ?", (idempotency_key,))
            if existing:
                duplicate = True
                record = existing
            else:
                if not conn.execute("SELECT 1 FROM patients WHERE id = ?", (patient_id,)).fetchone():
                    return fail(INVALID_INPUT, "Unknown patient.", field="patient_id")
                svc = _service(conn, service)
                if not svc:
                    return _bad_service(conn, service)
                slot = conn.execute(
                    "SELECT s.*, d.specialty FROM slots s JOIN doctors d ON d.id = s.doctor_id WHERE s.id = ?",
                    (slot_id,),
                ).fetchone()
                if not slot:
                    return fail(INVALID_INPUT, "That slot does not exist.", field="slot_id")
                if slot["specialty"] != svc["specialty"]:
                    return fail(INVALID_INPUT, "That doctor does not provide this service.", field="slot_id")
                if slot["date"] < config.today().isoformat():
                    return fail(INVALID_INPUT, "That slot is in the past.", field="slot_id")
                taken = conn.execute(
                    "UPDATE slots SET is_booked = 1 WHERE id = ? AND is_booked = 0", (slot_id,)
                ).rowcount
                if taken == 0:
                    return fail(CONFLICT, "That time slot was just taken.", field="slot_id")
                appt_id = db.new_id("APT")
                conn.execute(
                    """INSERT INTO appointments (id, patient_id, doctor_id, slot_id, service, date, time, status, idempotency_key)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (appt_id, patient_id, slot["doctor_id"], slot_id, service, slot["date"], slot["time"],
                     "confirmed", idempotency_key),
                )
                record = _appointment_record(conn, "a.id = ?", (appt_id,))
    except sqlite3.IntegrityError:
        # Concurrent request with the same key / same slot won the race.
        with db.connection() as conn:
            record = _appointment_record(conn, "a.idempotency_key = ?", (idempotency_key,))
        if not record:
            return fail(CONFLICT, "That time slot was just taken.", field="slot_id")
        duplicate = True
    faults.check("book_appointment", "after_commit")  # committed, but the response is "lost"
    return ok(appointment=record, duplicate=duplicate)


@tool("validate_appointment", args_schema=ValidateArgs)
@guarded("validate_appointment")
def validate_appointment(
    appointment_id: str | None = None,
    idempotency_key: str | None = None,
    expected_patient_id: str | None = None,
    expected_slot_id: int | None = None,
) -> dict:
    """Independently re-read the database and verify an appointment really exists and is confirmed."""
    if not appointment_id and not idempotency_key:
        return fail(INVALID_INPUT, "Provide an appointment id or idempotency key.")
    with db.connection() as conn:
        if appointment_id:
            record = _appointment_record(conn, "a.id = ?", (appointment_id,))
        else:
            record = _appointment_record(conn, "a.idempotency_key = ?", (idempotency_key,))
        if not record:
            return fail(NOT_FOUND, "No such appointment in the database.")
        slot = conn.execute("SELECT * FROM slots WHERE id = ?", (record["slot_id"],)).fetchone()
    problems = []
    if record["status"] != "confirmed":
        problems.append(f"status is '{record['status']}'")
    if not slot or not slot["is_booked"]:
        problems.append("slot is not marked as booked")
    if expected_patient_id and record["patient_id"] != expected_patient_id:
        problems.append("patient does not match")
    if expected_slot_id is not None and record["slot_id"] != expected_slot_id:
        problems.append("slot does not match")
    if problems:
        return fail(VALIDATION_FAILED, "Appointment verification failed: " + "; ".join(problems),
                    problems=problems, appointment_id=record["appointment_id"])
    return ok(valid=True, appointment=record)


CLINIC_TOOLS = [
    get_patient_details, register_patient, get_available_doctors,
    get_available_slots, book_appointment, validate_appointment,
]
