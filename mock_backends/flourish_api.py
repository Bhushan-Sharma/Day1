"""MOCK Flourish API (classes / workshops).

Endpoints
---------
GET  /classes?category=
GET  /classes/{class_id}
GET  /sessions?class_id=&category=&date_from=&date_to=   (live seat availability)
GET  /customers/lookup?email=
POST /bookings                    (Idempotency-Key header supported)
GET  /bookings/{booking_id}
POST /_admin/faults               (test hook: simulate outages)

Business rules enforced server-side:
* Seats per booking: 1 .. class.max_seats_per_booking.
* Seats requested must not exceed seats remaining in the session.
* Bookings close 2 hours before the session starts; at most 90 days ahead.
* One booking per customer per session (duplicate protection).
"""
from __future__ import annotations

import threading
import uuid
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional

from fastapi import FastAPI, Header
from pydantic import BaseModel

from .common import Clock, api_error, install_fault_injection, stable_fraction, system_clock

MIN_LEAD_HOURS = 2
MAX_DAYS_AHEAD = 90
MAX_RANGE_DAYS = 31

CLASSES = [
    {
        "id": "cls_italian",
        "name": "Italian Cooking Basics",
        "category": "cooking",
        "description": "Hands-on fresh pasta and two classic sauces. Ingredients included.",
        "instructor": "Chef Marco Rossi",
        "location": "Flourish Kitchen Studio",
        "duration_minutes": 120,
        "price_per_seat": 65.0,
        "currency": "USD",
        "capacity": 10,
        "max_seats_per_booking": 4,
        "min_age": 16,
        "schedule": [(2, "18:30"), (5, "11:00")],  # Wed evening, Sat late morning
    },
    {
        "id": "cls_sourdough",
        "name": "Sourdough Bread Workshop",
        "category": "cooking",
        "description": "Learn starter care, shaping and baking. Take home a starter.",
        "instructor": "Hannah Brooks",
        "location": "Flourish Kitchen Studio",
        "duration_minutes": 180,
        "price_per_seat": 80.0,
        "currency": "USD",
        "capacity": 8,
        "max_seats_per_booking": 4,
        "min_age": 16,
        "schedule": [(6, "10:00")],  # Sunday morning
    },
    {
        "id": "cls_watercolor",
        "name": "Watercolor for Beginners",
        "category": "art",
        "description": "Brush control, color mixing and a finished landscape. Materials included.",
        "instructor": "Leah Kim",
        "location": "Flourish Art Room",
        "duration_minutes": 90,
        "price_per_seat": 45.0,
        "currency": "USD",
        "capacity": 12,
        "max_seats_per_booking": 6,
        "min_age": 12,
        "schedule": [(1, "18:00"), (3, "18:00")],  # Tue & Thu evenings
    },
    {
        "id": "cls_yoga",
        "name": "Sunrise Yoga",
        "category": "wellness",
        "description": "All-levels vinyasa flow. Mats provided.",
        "instructor": "Ravi Menon",
        "location": "Flourish Studio B",
        "duration_minutes": 60,
        "price_per_seat": 20.0,
        "currency": "USD",
        "capacity": 15,
        "max_seats_per_booking": 6,
        "min_age": 14,
        "schedule": [(d, "07:00") for d in range(7)],  # daily
    },
    {
        "id": "cls_pottery",
        "name": "Pottery Wheel Intro",
        "category": "art",
        "description": "Throw your first bowls on the wheel. Firing and glazing included.",
        "instructor": "Sam Ortega",
        "location": "Flourish Ceramics Lab",
        "duration_minutes": 120,
        "price_per_seat": 70.0,
        "currency": "USD",
        "capacity": 6,
        "max_seats_per_booking": 2,
        "min_age": 16,
        "schedule": [(4, "17:00"), (5, "14:00")],  # Fri evening, Sat afternoon
    },
]

SEED_CUSTOMERS = [
    {"id": "cus_2001", "full_name": "Alex Morgan", "email": "alex.morgan@example.com", "phone": "+15550001111"},
]


class NewCustomer(BaseModel):
    full_name: str
    email: str
    phone: Optional[str] = None


class BookingRequest(BaseModel):
    session_id: str
    seats: int
    customer_id: Optional[str] = None
    new_customer: Optional[NewCustomer] = None
    notes: Optional[str] = None


def _public_class(cls: dict) -> dict:
    data = {k: v for k, v in cls.items() if k != "schedule"}
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    data["weekly_schedule"] = [f"{days[d]} {t}" for d, t in cls["schedule"]]
    return data


class FlourishStore:
    def __init__(self, clock: Clock):
        self.clock = clock
        self.lock = threading.Lock()
        self.classes = {c["id"]: c for c in CLASSES}
        self.customers: Dict[str, dict] = {c["id"]: dict(c) for c in SEED_CUSTOMERS}
        self.bookings: Dict[str, dict] = {}
        self.idempotency: Dict[str, str] = {}
        self.seats_taken: Dict[str, int] = {}
        self._seed()

    def _seed(self) -> None:
        """Pre-fill sessions with existing bookings; a few sessions are sold out."""
        today = self.clock().date()
        for cls in CLASSES:
            for session in self._sessions_for(cls, today, today + timedelta(days=MAX_DAYS_AHEAD)):
                frac = stable_fraction(session["session_id"])
                if frac < 0.12:
                    taken = cls["capacity"]  # sold out
                else:
                    taken = int(frac * cls["capacity"] * 0.8)
                self.seats_taken[session["session_id"]] = taken

    def _sessions_for(self, cls: dict, d_from: date, d_to: date) -> List[dict]:
        out = []
        day = d_from
        while day <= d_to:
            for weekday, hhmm in cls["schedule"]:
                if day.weekday() == weekday:
                    h, m = (int(x) for x in hhmm.split(":"))
                    start = datetime.combine(day, time(h, m))
                    out.append(
                        {
                            "session_id": f"{cls['id']}_{start.strftime('%Y%m%d%H%M')}",
                            "class_id": cls["id"],
                            "start": start,
                            "end": start + timedelta(minutes=cls["duration_minutes"]),
                        }
                    )
            day += timedelta(days=1)
        return out

    def find_session(self, session_id: str) -> Optional[dict]:
        class_id, _, stamp = session_id.rpartition("_")
        cls = self.classes.get(class_id)
        if not cls or len(stamp) != 12:
            return None
        try:
            start = datetime.strptime(stamp, "%Y%m%d%H%M")
        except ValueError:
            return None
        for s in self._sessions_for(cls, start.date(), start.date()):
            if s["session_id"] == session_id:
                return s
        return None

    def booking_window_error(self, start: datetime) -> Optional[str]:
        now = self.clock()
        if start < now + timedelta(hours=MIN_LEAD_HOURS):
            return f"Bookings close {MIN_LEAD_HOURS} hours before the class starts."
        if start.date() > now.date() + timedelta(days=MAX_DAYS_AHEAD):
            return f"Classes can be booked at most {MAX_DAYS_AHEAD} days ahead."
        return None

    def session_view(self, s: dict) -> dict:
        cls = self.classes[s["class_id"]]
        taken = self.seats_taken.get(s["session_id"], 0)
        seats_left = max(cls["capacity"] - taken, 0)
        closed = self.booking_window_error(s["start"]) is not None
        return {
            "session_id": s["session_id"],
            "class_id": cls["id"],
            "class_name": cls["name"],
            "start": s["start"].isoformat(timespec="minutes"),
            "end": s["end"].isoformat(timespec="minutes"),
            "location": cls["location"],
            "instructor": cls["instructor"],
            "price_per_seat": cls["price_per_seat"],
            "currency": cls["currency"],
            "capacity": cls["capacity"],
            "seats_left": seats_left,
            "bookable": seats_left > 0 and not closed,
        }


def create_flourish_app(clock: Optional[Clock] = None) -> FastAPI:
    clock = clock or system_clock
    app = FastAPI(title="Flourish API (MOCK)", version="1.0.0")
    store = FlourishStore(clock)
    app.state.store = store
    install_fault_injection(app)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "flourish-mock"}

    @app.get("/classes")
    async def list_classes(category: Optional[str] = None):
        classes = [c for c in store.classes.values() if not category or c["category"] == category.lower()]
        return {"classes": [_public_class(c) for c in classes]}

    @app.get("/classes/{class_id}")
    async def get_class(class_id: str):
        cls = store.classes.get(class_id)
        if not cls:
            return api_error(404, "class_not_found", f"No class with id '{class_id}'.")
        return {"class": _public_class(cls)}

    @app.get("/sessions")
    async def list_sessions(
        date_from: date,
        date_to: Optional[date] = None,
        class_id: Optional[str] = None,
        category: Optional[str] = None,
        only_bookable: bool = False,
    ):
        date_to = date_to or date_from
        if date_to < date_from:
            return api_error(422, "invalid_date_range", "date_to must be on or after date_from.")
        if (date_to - date_from).days > MAX_RANGE_DAYS:
            return api_error(422, "invalid_date_range", f"Date range may not exceed {MAX_RANGE_DAYS} days.")
        if class_id and class_id not in store.classes:
            return api_error(404, "class_not_found", f"No class with id '{class_id}'.")
        classes = [
            c
            for c in store.classes.values()
            if (not class_id or c["id"] == class_id) and (not category or c["category"] == category.lower())
        ]
        sessions = []
        with store.lock:
            for cls in classes:
                for s in store._sessions_for(cls, date_from, date_to):
                    view = store.session_view(s)
                    if only_bookable and not view["bookable"]:
                        continue
                    sessions.append(view)
        sessions.sort(key=lambda v: (v["start"], v["class_name"]))
        return {"date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "sessions": sessions}

    @app.get("/customers/lookup")
    async def lookup_customer(email: str):
        for c in store.customers.values():
            if c["email"].lower() == email.lower():
                return {"found": True, "customer": c}
        return {"found": False}

    @app.post("/bookings", status_code=201)
    async def create_booking(req: BookingRequest, idempotency_key: Optional[str] = Header(None)):
        with store.lock:
            if idempotency_key and idempotency_key in store.idempotency:
                return {"booking": store.bookings[store.idempotency[idempotency_key]], "idempotent_replay": True}

            session = store.find_session(req.session_id)
            if not session:
                return api_error(404, "session_not_found", f"No class session with id '{req.session_id}'.")
            cls = store.classes[session["class_id"]]
            window_error = store.booking_window_error(session["start"])
            if window_error:
                return api_error(422, "outside_booking_window", window_error)
            if req.seats < 1 or req.seats > cls["max_seats_per_booking"]:
                return api_error(
                    422,
                    "invalid_seat_count",
                    f"Seats per booking must be between 1 and {cls['max_seats_per_booking']} for this class.",
                )

            if req.customer_id:
                customer = store.customers.get(req.customer_id)
                if not customer:
                    return api_error(404, "unknown_customer", f"Unknown customer '{req.customer_id}'.")
            elif req.new_customer:
                nc = req.new_customer
                existing = next((c for c in store.customers.values() if c["email"].lower() == nc.email.lower()), None)
                customer = existing or {
                    "id": f"cus_{uuid.uuid4().hex[:6]}",
                    "full_name": nc.full_name.strip(),
                    "email": nc.email,
                    "phone": nc.phone or "",
                }
            else:
                return api_error(422, "missing_customer", "Provide customer_id or new_customer.")

            for b in store.bookings.values():
                if b["customer_id"] == customer["id"] and b["session_id"] == req.session_id and b["status"] == "confirmed":
                    return api_error(
                        409,
                        "duplicate_booking",
                        "This customer already has a booking for this class session.",
                        existing_booking_id=b["id"],
                    )

            seats_left = cls["capacity"] - store.seats_taken.get(req.session_id, 0)
            if req.seats > seats_left:
                return api_error(
                    409,
                    "insufficient_seats",
                    f"Only {max(seats_left, 0)} seat(s) left in this session.",
                    seats_left=max(seats_left, 0),
                )

            store.customers.setdefault(customer["id"], customer)
            store.seats_taken[req.session_id] = store.seats_taken.get(req.session_id, 0) + req.seats
            booking_id = f"FL-{uuid.uuid4().hex[:8].upper()}"
            record = {
                "id": booking_id,
                "status": "confirmed",
                "session_id": req.session_id,
                "class_id": cls["id"],
                "class_name": cls["name"],
                "start": session["start"].isoformat(timespec="minutes"),
                "location": cls["location"],
                "seats": req.seats,
                "price_per_seat": cls["price_per_seat"],
                "total_price": round(cls["price_per_seat"] * req.seats, 2),
                "currency": cls["currency"],
                "customer_id": customer["id"],
                "customer_name": customer["full_name"],
                "notes": req.notes or "",
                "created_at": clock().isoformat(timespec="seconds"),
            }
            store.bookings[booking_id] = record
            if idempotency_key:
                store.idempotency[idempotency_key] = booking_id
            return {"booking": record, "idempotent_replay": False}

    @app.get("/bookings/{booking_id}")
    async def get_booking(booking_id: str):
        record = store.bookings.get(booking_id.upper())
        if not record:
            return api_error(404, "booking_not_found", f"No booking with id '{booking_id}'.")
        return {"booking": record}

    # Test hook: consume seats as if other customers booked concurrently.
    @app.post("/_admin/consume-seats")
    async def consume(session_id: str, seats: int):
        store.seats_taken[session_id] = store.seats_taken.get(session_id, 0) + seats
        return {"ok": True}

    return app
