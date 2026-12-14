"""MOCK Clinic Management API.

Endpoints
---------
GET  /appointment-types
GET  /providers?specialty=&appointment_type_id=
GET  /availability?appointment_type_id=&date_from=&date_to=&provider_id=
GET  /patients/lookup?date_of_birth=&phone=&email=
POST /appointments                (Idempotency-Key header supported)
GET  /appointments/{appointment_id}
POST /_admin/faults               (test hook: simulate outages)

Business rules enforced server-side (the agent's validation layer mirrors them,
but the backend is the source of truth):
* 30-minute slot grid inside each provider's working hours.
* Appointment must start >= 60 minutes from now and <= 60 days ahead.
* Appointment type must match the provider's specialty.
* Pediatric check-ups only for patients under 18.
* A slot can only be booked once; a patient cannot hold overlapping appointments.
"""
from __future__ import annotations

import threading
import uuid
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional

from fastapi import FastAPI, Header, Query
from pydantic import BaseModel

from .common import (
    Clock,
    api_error,
    install_fault_injection,
    parse_iso_datetime,
    stable_fraction,
    system_clock,
)

SLOT_MINUTES = 30
MIN_LEAD_MINUTES = 60
MAX_DAYS_AHEAD = 60
MAX_RANGE_DAYS = 14

APPOINTMENT_TYPES = [
    {
        "id": "general_consultation",
        "name": "General Consultation",
        "duration_minutes": 30,
        "specialties": ["general_practice"],
        "description": "Consultation for a new or ongoing health concern.",
    },
    {
        "id": "annual_physical",
        "name": "Annual Physical",
        "duration_minutes": 60,
        "specialties": ["general_practice"],
        "description": "Yearly preventive health examination.",
    },
    {
        "id": "follow_up",
        "name": "Follow-up Visit",
        "duration_minutes": 30,
        "specialties": ["general_practice", "pediatrics", "dermatology"],
        "description": "Follow-up on a previous visit with the same specialty.",
    },
    {
        "id": "pediatric_checkup",
        "name": "Pediatric Check-up",
        "duration_minutes": 30,
        "specialties": ["pediatrics"],
        "max_patient_age": 17,
        "description": "Routine check-up for children and teenagers (under 18).",
    },
    {
        "id": "skin_consultation",
        "name": "Skin Consultation",
        "duration_minutes": 30,
        "specialties": ["dermatology"],
        "description": "Assessment of skin, hair or nail conditions.",
    },
]

PROVIDERS = [
    {
        "id": "prov_smith",
        "name": "Dr. John Smith",
        "specialty": "general_practice",
        "working_days": [0, 1, 2, 3, 4],  # Mon-Fri
        "hours": [("09:00", "12:00"), ("13:00", "17:00")],
    },
    {
        "id": "prov_chen",
        "name": "Dr. Wei Chen",
        "specialty": "general_practice",
        "working_days": [1, 2, 3, 5],  # Tue, Wed, Thu, Sat
        "hours": [("08:00", "12:00")],
    },
    {
        "id": "prov_patel",
        "name": "Dr. Priya Patel",
        "specialty": "pediatrics",
        "working_days": [0, 2, 4],  # Mon, Wed, Fri
        "hours": [("09:00", "13:00"), ("14:00", "16:00")],
    },
    {
        "id": "prov_garcia",
        "name": "Dr. Maria Garcia",
        "specialty": "dermatology",
        "working_days": [1, 3, 5],  # Tue, Thu, Sat
        "hours": [("10:00", "14:00")],
    },
]

SEED_PATIENTS = [
    {
        "id": "pat_1001",
        "full_name": "Jane Doe",
        "date_of_birth": "1985-04-12",
        "phone": "+15551234567",
        "email": "jane.doe@example.com",
    },
    {
        "id": "pat_1002",
        "full_name": "Tom Lee",
        "date_of_birth": "2017-06-01",
        "phone": "+15559876543",
        "email": "lee.family@example.com",
    },
]


class NewPatient(BaseModel):
    full_name: str
    date_of_birth: date
    phone: str
    email: Optional[str] = None


class AppointmentRequest(BaseModel):
    provider_id: str
    appointment_type_id: str
    start: str
    patient_id: Optional[str] = None
    new_patient: Optional[NewPatient] = None
    reason: Optional[str] = None


def _parse_hhmm(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def _age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


class ClinicStore:
    def __init__(self, clock: Clock):
        self.clock = clock
        self.lock = threading.Lock()
        self.types = {t["id"]: t for t in APPOINTMENT_TYPES}
        self.providers = {p["id"]: p for p in PROVIDERS}
        self.patients: Dict[str, dict] = {p["id"]: dict(p) for p in SEED_PATIENTS}
        self.appointments: Dict[str, dict] = {}
        self.idempotency: Dict[str, str] = {}
        # (provider_id, slot_start_iso) -> appointment_id or "seed"
        self.booked_slots: Dict[tuple, str] = {}
        self._seed_existing_bookings()

    # -- seeding ---------------------------------------------------------
    def _seed_existing_bookings(self) -> None:
        """Mark ~35% of slots in the next 30 days as taken by other patients."""
        today = self.clock().date()
        for provider in PROVIDERS:
            for offset in range(0, 31):
                day = today + timedelta(days=offset)
                for slot in self._grid_slots(provider, day):
                    if stable_fraction(provider["id"], slot.isoformat()) < 0.35:
                        self.booked_slots[(provider["id"], slot.isoformat())] = "seed"

    # -- schedule helpers ------------------------------------------------
    def _grid_slots(self, provider: dict, day: date) -> List[datetime]:
        if day.weekday() not in provider["working_days"]:
            return []
        slots = []
        for start_s, end_s in provider["hours"]:
            cursor = datetime.combine(day, _parse_hhmm(start_s))
            end = datetime.combine(day, _parse_hhmm(end_s))
            while cursor + timedelta(minutes=SLOT_MINUTES) <= end:
                slots.append(cursor)
                cursor += timedelta(minutes=SLOT_MINUTES)
        return slots

    def _sub_slots(self, start: datetime, duration: int) -> List[datetime]:
        return [start + timedelta(minutes=SLOT_MINUTES * i) for i in range(duration // SLOT_MINUTES)]

    def slot_is_free(self, provider: dict, start: datetime, duration: int) -> bool:
        grid = set(self._grid_slots(provider, start.date()))
        for sub in self._sub_slots(start, duration):
            if sub not in grid or (provider["id"], sub.isoformat()) in self.booked_slots:
                return False
        return True

    def bookable_window(self, start: datetime) -> Optional[str]:
        now = self.clock()
        if start < now + timedelta(minutes=MIN_LEAD_MINUTES):
            return f"Appointments must be booked at least {MIN_LEAD_MINUTES} minutes in advance."
        if start.date() > now.date() + timedelta(days=MAX_DAYS_AHEAD):
            return f"Appointments can be booked at most {MAX_DAYS_AHEAD} days ahead."
        return None

    def available_slots(self, appt_type: dict, providers: List[dict], d_from: date, d_to: date) -> List[dict]:
        results = []
        day = d_from
        while day <= d_to:
            for provider in providers:
                for start in self._grid_slots(provider, day):
                    if self.bookable_window(start):
                        continue
                    if self.slot_is_free(provider, start, appt_type["duration_minutes"]):
                        end = start + timedelta(minutes=appt_type["duration_minutes"])
                        results.append(
                            {
                                "provider_id": provider["id"],
                                "provider_name": provider["name"],
                                "appointment_type_id": appt_type["id"],
                                "start": start.isoformat(timespec="minutes"),
                                "end": end.isoformat(timespec="minutes"),
                            }
                        )
            day += timedelta(days=1)
        results.sort(key=lambda s: (s["start"], s["provider_name"]))
        return results


def create_clinic_app(clock: Optional[Clock] = None) -> FastAPI:
    clock = clock or system_clock
    app = FastAPI(title="Clinic Management API (MOCK)", version="1.0.0")
    store = ClinicStore(clock)
    app.state.store = store
    install_fault_injection(app)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "clinic-mock"}

    @app.get("/appointment-types")
    async def list_appointment_types():
        return {"appointment_types": APPOINTMENT_TYPES}

    @app.get("/providers")
    async def list_providers(specialty: Optional[str] = None, appointment_type_id: Optional[str] = None):
        providers = list(store.providers.values())
        if specialty:
            providers = [p for p in providers if p["specialty"] == specialty]
        if appointment_type_id:
            appt = store.types.get(appointment_type_id)
            if not appt:
                return api_error(404, "unknown_appointment_type", f"Unknown appointment type '{appointment_type_id}'.")
            providers = [p for p in providers if p["specialty"] in appt["specialties"]]
        return {
            "providers": [
                {
                    "id": p["id"],
                    "name": p["name"],
                    "specialty": p["specialty"],
                    "working_days": [
                        ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][d] for d in p["working_days"]
                    ],
                    "hours": ["-".join(h) for h in p["hours"]],
                }
                for p in providers
            ]
        }

    @app.get("/availability")
    async def availability(
        appointment_type_id: str,
        date_from: date,
        date_to: Optional[date] = None,
        provider_id: Optional[str] = None,
    ):
        appt = store.types.get(appointment_type_id)
        if not appt:
            return api_error(404, "unknown_appointment_type", f"Unknown appointment type '{appointment_type_id}'.")
        date_to = date_to or date_from
        if date_to < date_from:
            return api_error(422, "invalid_date_range", "date_to must be on or after date_from.")
        if (date_to - date_from).days > MAX_RANGE_DAYS:
            return api_error(422, "invalid_date_range", f"Date range may not exceed {MAX_RANGE_DAYS} days.")
        if provider_id:
            provider = store.providers.get(provider_id)
            if not provider:
                return api_error(404, "unknown_provider", f"Unknown provider '{provider_id}'.")
            if provider["specialty"] not in appt["specialties"]:
                return api_error(
                    422,
                    "provider_type_mismatch",
                    f"{provider['name']} does not offer '{appt['name']}'.",
                    provider_specialty=provider["specialty"],
                )
            providers = [provider]
        else:
            providers = [p for p in store.providers.values() if p["specialty"] in appt["specialties"]]
        with store.lock:
            slots = store.available_slots(appt, providers, date_from, date_to)
        return {
            "appointment_type_id": appointment_type_id,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "slots": slots,
        }

    @app.get("/patients/lookup")
    async def lookup_patient(
        date_of_birth: date,
        phone: Optional[str] = None,
        email: Optional[str] = None,
    ):
        if not phone and not email:
            return api_error(422, "missing_identifier", "Provide phone or email together with date_of_birth.")
        for patient in store.patients.values():
            if patient["date_of_birth"] != date_of_birth.isoformat():
                continue
            if (phone and patient["phone"] == phone) or (email and patient["email"].lower() == email.lower()):
                return {"found": True, "patient": patient}
        return {"found": False}

    @app.post("/appointments", status_code=201)
    async def create_appointment(req: AppointmentRequest, idempotency_key: Optional[str] = Header(None)):
        with store.lock:
            if idempotency_key and idempotency_key in store.idempotency:
                existing = store.appointments[store.idempotency[idempotency_key]]
                return {"appointment": existing, "idempotent_replay": True}

            appt = store.types.get(req.appointment_type_id)
            if not appt:
                return api_error(404, "unknown_appointment_type", f"Unknown appointment type '{req.appointment_type_id}'.")
            provider = store.providers.get(req.provider_id)
            if not provider:
                return api_error(404, "unknown_provider", f"Unknown provider '{req.provider_id}'.")
            if provider["specialty"] not in appt["specialties"]:
                return api_error(422, "provider_type_mismatch", f"{provider['name']} does not offer '{appt['name']}'.")
            start = parse_iso_datetime(req.start)
            if not start:
                return api_error(422, "invalid_start", "start must be an ISO-8601 local datetime, e.g. 2026-12-12T11:30.")
            window_error = store.bookable_window(start)
            if window_error:
                return api_error(422, "outside_booking_window", window_error)

            # Resolve patient.
            if req.patient_id:
                patient = store.patients.get(req.patient_id)
                if not patient:
                    return api_error(404, "unknown_patient", f"Unknown patient '{req.patient_id}'.")
            elif req.new_patient:
                np = req.new_patient
                if np.date_of_birth >= clock().date():
                    return api_error(422, "invalid_date_of_birth", "Date of birth must be in the past.")
                patient = {
                    "id": f"pat_{uuid.uuid4().hex[:6]}",
                    "full_name": np.full_name.strip(),
                    "date_of_birth": np.date_of_birth.isoformat(),
                    "phone": np.phone,
                    "email": np.email or "",
                }
            else:
                return api_error(422, "missing_patient", "Provide patient_id or new_patient.")

            max_age = appt.get("max_patient_age")
            if max_age is not None:
                age = _age_on(date.fromisoformat(patient["date_of_birth"]), start.date())
                if age > max_age:
                    return api_error(
                        422,
                        "patient_age_not_eligible",
                        f"'{appt['name']}' is only for patients aged {max_age} or younger.",
                    )

            end = start + timedelta(minutes=appt["duration_minutes"])
            for other in store.appointments.values():
                if other["patient_id"] != patient["id"] or other["status"] != "confirmed":
                    continue
                o_start = datetime.fromisoformat(other["start"])
                o_end = datetime.fromisoformat(other["end"])
                if start < o_end and o_start < end:
                    return api_error(
                        409,
                        "duplicate_booking",
                        "This patient already has an appointment at that time.",
                        existing_appointment_id=other["id"],
                    )

            if not store.slot_is_free(provider, start, appt["duration_minutes"]):
                return api_error(409, "slot_unavailable", "The requested slot is no longer available.")

            if patient["id"] not in store.patients:
                store.patients[patient["id"]] = patient
            appointment_id = f"APT-{uuid.uuid4().hex[:8].upper()}"
            record = {
                "id": appointment_id,
                "status": "confirmed",
                "provider_id": provider["id"],
                "provider_name": provider["name"],
                "appointment_type_id": appt["id"],
                "appointment_type_name": appt["name"],
                "start": start.isoformat(timespec="minutes"),
                "end": end.isoformat(timespec="minutes"),
                "patient_id": patient["id"],
                "patient_name": patient["full_name"],
                "reason": req.reason or "",
                "created_at": clock().isoformat(timespec="seconds"),
            }
            for sub in store._sub_slots(start, appt["duration_minutes"]):
                store.booked_slots[(provider["id"], sub.isoformat())] = appointment_id
            store.appointments[appointment_id] = record
            if idempotency_key:
                store.idempotency[idempotency_key] = appointment_id
            return {"appointment": record, "idempotent_replay": False}

    @app.get("/appointments/{appointment_id}")
    async def get_appointment(appointment_id: str):
        record = store.appointments.get(appointment_id.upper())
        if not record:
            return api_error(404, "appointment_not_found", f"No appointment with id '{appointment_id}'.")
        return {"appointment": record}

    # Test hook: occupy a slot as if another patient booked it concurrently.
    @app.post("/_admin/occupy")
    async def occupy(provider_id: str = Query(...), start: str = Query(...)):
        store.booked_slots[(provider_id, datetime.fromisoformat(start).isoformat())] = "external"
        return {"ok": True}

    return app
