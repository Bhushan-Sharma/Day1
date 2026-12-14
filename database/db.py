"""SQLite connection helpers, schema creation and demo seed data."""
from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Iterator

import config
from database.models import SCHEMA
from parsing import normalize_phone

SLOT_HORIZON_DAYS = 14
SLOT_TIMES = [f"{h:02d}:{m:02d}" for h in (9, 10, 11) for m in (0, 30)] + [
    f"{h:02d}:{m:02d}" for h in (14, 15, 16) for m in (0, 30)
]

_db_path: Path | None = None
_initialised: set[str] = set()


def configure(path: str | Path | None) -> None:
    """Point the data layer at a specific SQLite file (used by tests/UI)."""
    global _db_path
    _db_path = Path(path) if path else None


def get_db_path() -> Path:
    return _db_path or config.get_settings().db_path


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    """Transactional connection: commit on success, rollback on error."""
    path = get_db_path()
    if str(path) not in _initialised:
        init_db()
    conn = _connect(path)
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# ----------------------------------------------------------------- seeding
SERVICES = [
    ("dental_cleaning", "Dental Cleaning", "dentistry", 30, 8000,
     "dental cleaning|teeth cleaning|teeth clean|tooth cleaning|dental hygiene"),
    ("dental_checkup", "Dental Checkup", "dentistry", 30, 6000,
     "dental checkup|dental check-up|dental exam|dentist checkup|toothache|dental appointment|dentist"),
    ("general_consultation", "General Consultation", "general", 30, 5000,
     "general consultation|consultation|general checkup|general check-up|doctor visit|see a doctor|gp|physician"),
    ("eye_exam", "Eye Exam", "ophthalmology", 30, 7000,
     "eye exam|eye test|eye checkup|eye check-up|vision test|eye appointment"),
    ("skin_consultation", "Skin Consultation", "dermatology", 30, 9000,
     "skin consultation|dermatology|dermatologist|skin check|skin appointment|rash"),
]
DOCTORS = [
    ("D001", "Dr. Emily Carter", "dentistry"),
    ("D002", "Dr. Raj Patel", "dentistry"),
    ("D003", "Dr. Sarah Lee", "general"),
    ("D004", "Dr. Tom Nguyen", "ophthalmology"),
    ("D005", "Dr. Maria Garcia", "dermatology"),
]
PATIENTS = [
    ("P001", "Alice Johnson", "+1-555-010-1001", "alice@example.com"),
    ("P002", "Bob Smith", "+1-555-010-1002", "bob@example.com"),
]
CUSTOMERS = [
    ("C001", "Carol White", "+1-555-020-2001", "carol@example.com"),
    ("C002", "Dave Brown", "+1-555-020-2002", "dave@example.com"),
]
# id, code, name, category, price_cents, stock, description, tags
PRODUCTS = [
    ("F001", "red_roses", "Red Roses", "roses", 350, 200, "Classic long-stem red roses (per stem)", "rose flower red romantic"),
    ("F002", "white_roses", "White Roses", "roses", 325, 120, "Elegant white roses (per stem)", "rose flower white wedding"),
    ("F003", "pink_roses", "Pink Roses", "roses", 325, 100, "Soft pink roses (per stem)", "rose flower pink"),
    ("F004", "tulips_mixed", "Mixed Tulips", "tulips", 250, 150, "Assorted colour tulips (per stem)", "tulip flower spring mixed"),
    ("F005", "sunflowers", "Sunflowers", "sunflowers", 200, 80, "Bright sunflowers (per stem)", "sunflower flower yellow"),
    ("F006", "white_lilies", "White Lilies", "lilies", 400, 60, "Fragrant white lilies (per stem)", "lily lilies flower white"),
    ("F007", "purple_orchids", "Purple Orchids", "orchids", 1200, 15, "Potted purple orchid", "orchid flower purple potted"),
    ("F008", "carnations", "Carnations", "carnations", 150, 300, "Long-lasting carnations (per stem)", "carnation flower"),
    ("F009", "mixed_bouquet", "Mixed Seasonal Bouquet", "bouquets", 3500, 20, "Ready-made seasonal bouquet", "bouquet mixed seasonal gift"),
]


def init_db(reset: bool = False) -> None:
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if reset and path.exists():
        path.unlink()
    conn = _connect(path)
    try:
        conn.executescript(SCHEMA)
        if not conn.execute("SELECT 1 FROM doctors LIMIT 1").fetchone():
            conn.executemany("INSERT INTO services VALUES (?,?,?,?,?,?)", SERVICES)
            conn.executemany("INSERT INTO doctors VALUES (?,?,?)", DOCTORS)
            conn.executemany(
                "INSERT INTO patients (id,name,phone,email) VALUES (?,?,?,?)",
                [(i, n, normalize_phone(p), e) for i, n, p, e in PATIENTS],
            )
            conn.executemany(
                "INSERT INTO customers (id,name,phone,email) VALUES (?,?,?,?)",
                [(i, n, normalize_phone(p), e) for i, n, p, e in CUSTOMERS],
            )
            conn.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?,?)", PRODUCTS)
        _generate_slots(conn)
        conn.commit()
    finally:
        conn.close()
    _initialised.add(str(path))


def ensure_slots() -> None:
    """Keep a rolling window of future slots (idempotent)."""
    with connection() as conn:
        _generate_slots(conn)


def _generate_slots(conn: sqlite3.Connection) -> None:
    """Generate slots for every doctor, every day (demo clinic is open daily).

    A deterministic subset is pre-booked so availability looks realistic.
    """
    today = config.today()
    doctors = [r["id"] for r in conn.execute("SELECT id FROM doctors ORDER BY id")]
    for day_idx in range(SLOT_HORIZON_DAYS):
        day = (today + timedelta(days=day_idx)).isoformat()
        for d_idx, doc in enumerate(doctors):
            for t_idx, t in enumerate(SLOT_TIMES):
                booked = 1 if (day_idx * 7 + t_idx * 3 + d_idx * 5) % 6 == 0 else 0
                conn.execute(
                    "INSERT OR IGNORE INTO slots (doctor_id, date, time, is_booked) VALUES (?,?,?,?)",
                    (doc, day, t, booked),
                )


# ------------------------------------------------- catalog helpers (for NLU)
def list_services() -> list[dict]:
    with connection() as conn:
        rows = conn.execute("SELECT * FROM services ORDER BY code").fetchall()
    return [{**dict(r), "aliases": [a for a in r["aliases"].split("|") if a]} for r in rows]


def list_doctors() -> list[dict]:
    with connection() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM doctors ORDER BY id")]


def list_products() -> list[dict]:
    with connection() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM products ORDER BY id")]
