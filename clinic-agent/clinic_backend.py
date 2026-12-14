"""
Clinic backend: the "system of record" the agent acts on.

This is a self-contained SQLite implementation so the agent runs end to end
out of the box. To plug in a real clinic system (Epic/Cerner FHIR, Practo,
Zocdoc, a custom EMR), keep these function signatures and replace the bodies
with HTTP calls -- the agent and tool layer need no changes.

Business rules live HERE, not in the prompt: lead time, change window, the cap
on active bookings per number, double-booking, and the atomicity of a move.
A wrong or adversarial model cannot talk its way past them.
"""
from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timedelta, date, time
from typing import Any

DB_PATH = os.environ.get("CLINIC_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "clinic.db"))
DEFAULT_CC = os.environ.get("CLINIC_DEFAULT_CC", "+91")

SLOT_MINUTES = 30
CLINIC_OPEN = time(9, 0)
CLINIC_CLOSE = time(17, 0)
LUNCH = (time(13, 0), time(14, 0))
DAYS_BOOKABLE = 21

# --- policy enforced by the system of record ------------------------------
MIN_LEAD_MINUTES = 60          # nothing may be booked closer than this
CHANGE_WINDOW_MINUTES = 60     # nothing may be moved/cancelled inside this
MAX_ACTIVE_PER_PHONE = 3       # open bookings one number may hold

DOCTORS = [
    ("Dr. Anita Rao", "General Physician", "Room 101"),
    ("Dr. Vikram Shah", "General Physician", "Room 102"),
    ("Dr. Meera Nair", "Pediatrics", "Room 201"),
    ("Dr. Imran Qureshi", "Dermatology", "Room 203"),
    ("Dr. Sunita Das", "Cardiology", "Room 305"),
    ("Dr. Ravi Menon", "Orthopedics", "Room 310"),
]


def normalize_phone(raw: str | None) -> str:
    """One canonical form, so '98200 11223' and '+91 98200 11223' are the same patient."""
    if not raw:
        return ""
    digits = re.sub(r"[^\d+]", "", str(raw))
    plus = digits.startswith("+")
    digits = re.sub(r"\D", "", digits)
    if not 7 <= len(digits) <= 15:
        return ""
    if plus:
        return "+" + digits
    if len(digits) == 10 and DEFAULT_CC:
        return f"{DEFAULT_CC}{digits}"
    return "+" + digits


def _conn() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db(reset: bool = False) -> None:
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    con = _conn()
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            specialty TEXT NOT NULL,
            room TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doctor_id INTEGER NOT NULL REFERENCES doctors(id),
            start_at TEXT NOT NULL,              -- ISO 'YYYY-MM-DD HH:MM'
            minutes INTEGER NOT NULL,
            is_booked INTEGER NOT NULL DEFAULT 0,
            UNIQUE (doctor_id, start_at)
        );
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference TEXT NOT NULL UNIQUE,
            slot_id INTEGER NOT NULL REFERENCES slots(id),
            patient_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            reason TEXT,
            status TEXT NOT NULL DEFAULT 'confirmed',   -- confirmed | cancelled | rescheduled
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_slots_lookup ON slots(doctor_id, start_at, is_booked);
        CREATE INDEX IF NOT EXISTS idx_appt_phone ON appointments(phone);
        """
    )
    con.commit()
    con.close()


def seed(reset: bool = True) -> None:
    """Create doctors and open slots for the next DAYS_BOOKABLE days."""
    init_db(reset=reset)
    con = _conn()
    for name, specialty, room in DOCTORS:
        con.execute(
            "INSERT OR IGNORE INTO doctors (name, specialty, room) VALUES (?,?,?)",
            (name, specialty, room),
        )
    con.commit()

    doctors = con.execute("SELECT id FROM doctors").fetchall()
    today = date.today()
    rows: list[tuple[int, str, int]] = []
    for offset in range(DAYS_BOOKABLE):
        day = today + timedelta(days=offset)
        if day.weekday() >= 5:            # clinic closed Sat/Sun
            continue
        for doc in doctors:
            cursor = datetime.combine(day, CLINIC_OPEN)
            end = datetime.combine(day, CLINIC_CLOSE)
            while cursor < end:
                if not (LUNCH[0] <= cursor.time() < LUNCH[1]):
                    # a doctor is not in every day: thin the grid deterministically
                    if (doc["id"] + offset + cursor.hour) % 4 != 0:
                        rows.append((doc["id"], cursor.strftime("%Y-%m-%d %H:%M"), SLOT_MINUTES))
                cursor += timedelta(minutes=SLOT_MINUTES)
    con.executemany(
        "INSERT OR IGNORE INTO slots (doctor_id, start_at, minutes) VALUES (?,?,?)", rows
    )
    con.commit()
    con.close()


def _ensure_seeded() -> None:
    if not os.path.exists(DB_PATH):
        seed(reset=False)


# --------------------------------------------------------------------------
# Operations the agent is allowed to perform
# --------------------------------------------------------------------------

def list_specialties() -> dict[str, Any]:
    _ensure_seeded()
    con = _conn()
    rows = con.execute(
        "SELECT specialty, GROUP_CONCAT(name, ', ') AS doctors FROM doctors GROUP BY specialty"
    ).fetchall()
    con.close()
    return {"specialties": [dict(r) for r in rows]}


def find_doctors(specialty: str | None = None, name: str | None = None) -> dict[str, Any]:
    _ensure_seeded()
    con = _conn()
    sql = "SELECT id, name, specialty, room FROM doctors WHERE 1=1"
    args: list[Any] = []
    if specialty:
        sql += " AND lower(specialty) LIKE ?"
        args.append(f"%{specialty.lower()}%")
    if name:
        sql += " AND lower(name) LIKE ?"
        args.append(f"%{name.lower()}%")
    rows = con.execute(sql, args).fetchall()
    con.close()
    return {"doctors": [dict(r) for r in rows]}


def find_available_slots(
    specialty: str | None = None,
    doctor_name: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    part_of_day: str | None = None,
    limit: int = 12,
) -> dict[str, Any]:
    """Open slots, soonest first. Dates are 'YYYY-MM-DD'. part_of_day: morning|afternoon.
    Never offers a slot inside the lead-time window, so an offer is always bookable."""
    _ensure_seeded()
    earliest = (datetime.now() + timedelta(minutes=MIN_LEAD_MINUTES)).strftime("%Y-%m-%d %H:%M")
    date_from = date_from or date.today().isoformat()
    date_to = date_to or (date.today() + timedelta(days=DAYS_BOOKABLE)).isoformat()
    for value in (date_from, date_to):          # defensive: these reach date() in SQL
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(value)):
            return {"count": 0, "slots": [], "error": "bad_date", "message": "Dates must be YYYY-MM-DD."}

    sql = """
        SELECT s.id AS slot_id, s.start_at, s.minutes,
               d.name AS doctor, d.specialty, d.room
        FROM slots s JOIN doctors d ON d.id = s.doctor_id
        WHERE s.is_booked = 0
          AND s.start_at > ?
          AND date(s.start_at) BETWEEN ? AND ?
    """
    args: list[Any] = [earliest, date_from, date_to]
    if specialty:
        sql += " AND lower(d.specialty) LIKE ?"
        args.append(f"%{specialty.lower()}%")
    if doctor_name:
        sql += " AND lower(d.name) LIKE ?"
        args.append(f"%{doctor_name.lower()}%")
    if part_of_day == "morning":
        sql += " AND time(s.start_at) < '12:00'"
    elif part_of_day == "afternoon":
        sql += " AND time(s.start_at) >= '12:00'"
    sql += " ORDER BY s.start_at LIMIT ?"
    args.append(max(1, min(limit, 50)))

    con = _conn()
    rows = con.execute(sql, args).fetchall()
    con.close()
    slots = [
        {
            "slot_id": r["slot_id"],
            "doctor": r["doctor"],
            "specialty": r["specialty"],
            "room": r["room"],
            "when": _pretty(r["start_at"]),
            "start_at": r["start_at"],
            "minutes": r["minutes"],
        }
        for r in rows
    ]
    return {"count": len(slots), "slots": slots}


def book_appointment(
    slot_id: int, patient_name: str, phone: str, reason: str = ""
) -> dict[str, Any]:
    """Reserve a slot. Rejects double-booking, past/too-soon slots, the same patient
    twice in a day, and a number holding more than MAX_ACTIVE_PER_PHONE bookings."""
    _ensure_seeded()
    phone = normalize_phone(phone)
    if not phone:
        return {"ok": False, "error": "invalid_phone", "message": "A usable contact number is required."}
    con = _conn()
    try:
        con.execute("BEGIN IMMEDIATE")
        slot = con.execute(
            """SELECT s.id, s.start_at, s.is_booked, d.name AS doctor, d.room
               FROM slots s JOIN doctors d ON d.id = s.doctor_id WHERE s.id = ?""",
            (slot_id,),
        ).fetchone()
        if slot is None:
            return {"ok": False, "error": "no_such_slot", "message": f"Slot {slot_id} does not exist."}
        if slot["is_booked"]:
            return {"ok": False, "error": "slot_taken",
                    "message": "That slot was just taken. Offer the patient another time."}
        starts = datetime.strptime(slot["start_at"], "%Y-%m-%d %H:%M")
        if starts <= datetime.now():
            return {"ok": False, "error": "in_the_past", "message": "That slot is in the past."}
        if starts < datetime.now() + timedelta(minutes=MIN_LEAD_MINUTES):
            return {"ok": False, "error": "too_soon",
                    "message": f"Bookings need {MIN_LEAD_MINUTES} minutes' notice. Offer a later slot."}

        clash = con.execute(
            """SELECT a.reference FROM appointments a
               JOIN slots s ON s.id = a.slot_id
               WHERE a.phone = ? AND a.status = 'confirmed' AND date(s.start_at) = date(?)""",
            (phone, slot["start_at"]),
        ).fetchone()
        if clash:
            return {"ok": False, "error": "duplicate_same_day",
                    "message": f"This patient already has appointment {clash['reference']} that day."}

        active = con.execute(
            """SELECT COUNT(*) AS n FROM appointments a JOIN slots s ON s.id = a.slot_id
               WHERE a.phone = ? AND a.status = 'confirmed' AND s.start_at > ?""",
            (phone, datetime.now().strftime("%Y-%m-%d %H:%M")),
        ).fetchone()["n"]
        if active >= MAX_ACTIVE_PER_PHONE:
            return {"ok": False, "error": "too_many_active",
                    "message": f"This number already holds {active} open appointments. "
                               "Ask the patient to cancel one, or pass the call to staff."}

        reference = _new_reference(con, slot_id)
        con.execute(
            """INSERT INTO appointments (reference, slot_id, patient_name, phone, reason, created_at)
               VALUES (?,?,?,?,?,?)""",
            (reference, slot_id, patient_name.strip(), phone, (reason or "").strip(),
             datetime.now().isoformat(timespec="seconds")),
        )
        con.execute("UPDATE slots SET is_booked = 1 WHERE id = ?", (slot_id,))
        con.commit()
        return {
            "ok": True,
            "reference": reference,
            "patient": patient_name.strip(),
            "doctor": slot["doctor"],
            "room": slot["room"],
            "when": _pretty(slot["start_at"]),
        }
    finally:
        if con.in_transaction:
            con.rollback()
        con.close()


def lookup_appointments(phone: str | None = None, reference: str | None = None,
                        include_inactive: bool = False) -> dict[str, Any]:
    """Confirmed bookings only by default -- cancelled and superseded rows stay out of
    the conversation unless someone deliberately asks for the history."""
    _ensure_seeded()
    if not phone and not reference:
        return {"ok": False, "error": "need_phone_or_reference"}
    con = _conn()
    sql = """SELECT a.reference, a.patient_name, a.phone, a.reason, a.status,
                    s.start_at, d.name AS doctor, d.specialty, d.room
             FROM appointments a
             JOIN slots s ON s.id = a.slot_id
             JOIN doctors d ON d.id = s.doctor_id WHERE 1=1"""
    args: list[Any] = []
    if phone:
        sql += " AND a.phone = ?"
        args.append(normalize_phone(phone))
    if reference:
        sql += " AND upper(a.reference) = ?"
        args.append(reference.strip().upper())
    if not include_inactive:
        sql += " AND a.status = 'confirmed'"
    sql += " ORDER BY s.start_at"
    rows = con.execute(sql, args).fetchall()
    con.close()
    return {
        "appointments": [
            {
                "reference": r["reference"],
                "patient": r["patient_name"],
                "doctor": r["doctor"],
                "specialty": r["specialty"],
                "room": r["room"],
                "when": _pretty(r["start_at"]),
                "reason": r["reason"],
                "status": r["status"],
            }
            for r in rows
        ]
    }


def verify_caller(phone: str, patient_name: str | None = None,
                  reference: str | None = None) -> dict[str, Any]:
    """Prove the caller owns a booking before anything is read back or changed.
    Accepts phone + the name it is under, or phone + the booking reference."""
    _ensure_seeded()
    phone = normalize_phone(phone)
    if not phone or not (patient_name or reference):
        return {"ok": False, "error": "need_name_or_reference",
                "message": "Ask for the phone number plus either the name on the booking "
                           "or the reference."}
    con = _conn()
    rows = con.execute(
        """SELECT a.reference, a.patient_name FROM appointments a
           WHERE a.phone = ? AND a.status = 'confirmed'""",
        (phone,),
    ).fetchall()
    con.close()
    if not rows:
        return {"ok": False, "error": "no_match",
                "message": "No confirmed appointment on that number. Do not guess - offer to book a new one."}
    if reference:
        ok = any(r["reference"].upper() == reference.strip().upper() for r in rows)
    else:
        want = (patient_name or "").strip().lower()
        ok = any(r["patient_name"].strip().lower() == want
                 or want in r["patient_name"].strip().lower() for r in rows)
    if not ok:
        return {"ok": False, "error": "no_match",
                "message": "Those details do not match. Ask once more, then offer a staff call-back."}
    return {"ok": True, "verified": True, "appointments_on_file": len(rows), "_phone": phone}


def cancel_appointment(reference: str) -> dict[str, Any]:
    _ensure_seeded()
    con = _conn()
    try:
        con.execute("BEGIN IMMEDIATE")
        appt = con.execute(
            """SELECT a.id, a.slot_id, a.status, s.start_at FROM appointments a
               JOIN slots s ON s.id = a.slot_id WHERE upper(a.reference) = ?""",
            (reference.strip().upper(),),
        ).fetchone()
        if appt is None:
            return {"ok": False, "error": "not_found", "message": f"No appointment {reference}."}
        if appt["status"] != "confirmed":
            return {"ok": False, "error": "already_cancelled"}
        if _too_late(appt["start_at"]):
            return {"ok": False, "error": "too_late_to_change",
                    "message": f"That appointment is within {CHANGE_WINDOW_MINUTES} minutes. "
                               "Ask the patient to phone the clinic directly."}
        con.execute("UPDATE appointments SET status='cancelled' WHERE id = ?", (appt["id"],))
        con.execute("UPDATE slots SET is_booked = 0 WHERE id = ?", (appt["slot_id"],))
        con.commit()
        return {"ok": True, "reference": reference.strip().upper(), "status": "cancelled"}
    finally:
        if con.in_transaction:
            con.rollback()
        con.close()


def reschedule_appointment(reference: str, new_slot_id: int) -> dict[str, Any]:
    """Move a booking in ONE transaction: either the patient holds the new slot, or
    they still hold the old one. There is no in-between state where they hold neither."""
    _ensure_seeded()
    con = _conn()
    try:
        con.execute("BEGIN IMMEDIATE")
        old = con.execute(
            """SELECT a.id, a.slot_id, a.status, a.patient_name, a.phone, a.reason, s.start_at
               FROM appointments a JOIN slots s ON s.id = a.slot_id
               WHERE upper(a.reference) = ?""",
            (reference.strip().upper(),),
        ).fetchone()
        if old is None:
            return {"ok": False, "error": "not_found", "message": f"No appointment {reference}."}
        if old["status"] != "confirmed":
            return {"ok": False, "error": "not_active", "message": "That appointment is not active."}
        if _too_late(old["start_at"]):
            return {"ok": False, "error": "too_late_to_change",
                    "message": f"That appointment is within {CHANGE_WINDOW_MINUTES} minutes. "
                               "Ask the patient to phone the clinic directly."}

        new = con.execute(
            """SELECT s.id, s.start_at, s.is_booked, d.name AS doctor, d.room
               FROM slots s JOIN doctors d ON d.id = s.doctor_id WHERE s.id = ?""",
            (new_slot_id,),
        ).fetchone()
        if new is None:
            return {"ok": False, "error": "no_such_slot"}
        if new["is_booked"]:
            return {"ok": False, "error": "slot_taken", "message": "That new slot is already booked."}
        if new["id"] == old["slot_id"]:
            return {"ok": False, "error": "same_slot", "message": "That is the current time."}
        starts = datetime.strptime(new["start_at"], "%Y-%m-%d %H:%M")
        if starts < datetime.now() + timedelta(minutes=MIN_LEAD_MINUTES):
            return {"ok": False, "error": "too_soon",
                    "message": f"Bookings need {MIN_LEAD_MINUTES} minutes' notice."}

        new_reference = _new_reference(con, new_slot_id)
        con.execute("UPDATE slots SET is_booked = 0 WHERE id = ?", (old["slot_id"],))
        con.execute("UPDATE slots SET is_booked = 1 WHERE id = ?", (new_slot_id,))
        con.execute("UPDATE appointments SET status='rescheduled' WHERE id = ?", (old["id"],))
        con.execute(
            """INSERT INTO appointments (reference, slot_id, patient_name, phone, reason, created_at)
               VALUES (?,?,?,?,?,?)""",
            (new_reference, new_slot_id, old["patient_name"], old["phone"], old["reason"],
             datetime.now().isoformat(timespec="seconds")),
        )
        con.commit()
        return {
            "ok": True,
            "reference": new_reference,
            "previous_reference": reference.strip().upper(),
            "patient": old["patient_name"],
            "doctor": new["doctor"],
            "room": new["room"],
            "when": _pretty(new["start_at"]),
        }
    finally:
        if con.in_transaction:
            con.rollback()
        con.close()


# --------------------------------------------------------------------------
# helpers used by the guard layer
# --------------------------------------------------------------------------

def phone_for_reference(reference: str) -> str:
    con = _conn()
    row = con.execute(
        "SELECT phone FROM appointments WHERE upper(reference) = ? ORDER BY id DESC LIMIT 1",
        (str(reference).strip().upper(),),
    ).fetchone()
    con.close()
    return row["phone"] if row else ""


def reference_exists(reference: str) -> bool:
    _ensure_seeded()
    con = _conn()
    row = con.execute(
        "SELECT 1 FROM appointments WHERE upper(reference) = ?",
        (str(reference).strip().upper(),),
    ).fetchone()
    con.close()
    return row is not None


def _new_reference(con: sqlite3.Connection, slot_id: int) -> str:
    """References must stay unique even when a slot is booked, freed and booked again."""
    base = f"APT-{datetime.now().strftime('%y%m%d')}-{slot_id:05d}"
    candidate, n = base, 1
    while con.execute("SELECT 1 FROM appointments WHERE reference = ?", (candidate,)).fetchone():
        candidate, n = f"{base}-R{n}", n + 1
    return candidate


def _too_late(start_at: str) -> bool:
    return datetime.strptime(start_at, "%Y-%m-%d %H:%M") < datetime.now() + timedelta(
        minutes=CHANGE_WINDOW_MINUTES)


def _pretty(start_at: str) -> str:
    dt = datetime.strptime(start_at, "%Y-%m-%d %H:%M")
    return dt.strftime("%a %d %b %Y, %I:%M %p").replace(" 0", " ")


if __name__ == "__main__":
    seed()
    print(f"Seeded {DB_PATH}")
    print(list_specialties())
    print(find_available_slots(specialty="General", limit=3))
