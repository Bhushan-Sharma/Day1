"""Contract tests for the MOCK backends (the same tests can be pointed at real backends)."""
import httpx
import pytest

from mock_backends import create_clinic_app, create_flourish_app

from .conftest import NOW


@pytest.fixture
async def clinic():
    app = create_clinic_app(lambda: NOW)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://clinic") as c:
        yield c


@pytest.fixture
async def flourish():
    app = create_flourish_app(lambda: NOW)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://flourish") as c:
        yield c


NEW = {"full_name": "Sam Rivera", "date_of_birth": "1990-03-04", "phone": "+15552013344"}


async def test_clinic_availability_and_booking_conflicts(clinic):
    r = await clinic.get("/availability", params={"appointment_type_id": "general_consultation", "date_from": "2026-12-11", "provider_id": "prov_smith"})
    slots = r.json()["slots"]
    assert slots and all(s["start"].startswith("2026-12-11") for s in slots)
    slot = slots[0]
    body = {"provider_id": "prov_smith", "appointment_type_id": "general_consultation", "start": slot["start"], "new_patient": NEW}

    first = await clinic.post("/appointments", json=body, headers={"Idempotency-Key": "k1"})
    assert first.status_code == 201
    replay = await clinic.post("/appointments", json=body, headers={"Idempotency-Key": "k1"})
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["appointment"]["id"] == first.json()["appointment"]["id"]

    other = dict(body, new_patient=dict(NEW, full_name="Other Person"))
    conflict = await clinic.post("/appointments", json=other, headers={"Idempotency-Key": "k2"})
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "slot_unavailable"

    after = await clinic.get("/availability", params={"appointment_type_id": "general_consultation", "date_from": "2026-12-11", "provider_id": "prov_smith"})
    assert slot["start"] not in {s["start"] for s in after.json()["slots"]}

    status = await clinic.get(f"/appointments/{first.json()['appointment']['id']}")
    assert status.json()["appointment"]["status"] == "confirmed"


async def test_clinic_rules(clinic):
    # provider/type mismatch
    r = await clinic.get("/availability", params={"appointment_type_id": "skin_consultation", "date_from": "2026-12-11", "provider_id": "prov_smith"})
    assert r.json()["error"]["code"] == "provider_type_mismatch"
    # too soon
    r = await clinic.post("/appointments", json={"provider_id": "prov_smith", "appointment_type_id": "general_consultation", "start": "2026-12-10T08:30", "new_patient": NEW})
    assert r.json()["error"]["code"] == "outside_booking_window"
    # weekends: Dr Smith doesn't work Sunday
    r = await clinic.get("/availability", params={"appointment_type_id": "general_consultation", "date_from": "2026-12-13", "provider_id": "prov_smith"})
    assert r.json()["slots"] == []


async def test_clinic_patient_lookup_requires_dob(clinic):
    r = await clinic.get("/patients/lookup", params={"date_of_birth": "1985-04-12", "email": "JANE.DOE@example.com"})
    assert r.json()["patient"]["id"] == "pat_1001"
    r = await clinic.get("/patients/lookup", params={"date_of_birth": "1999-01-01", "email": "jane.doe@example.com"})
    assert r.json()["found"] is False


async def test_flourish_capacity_and_duplicates(flourish):
    r = await flourish.get("/sessions", params={"date_from": "2026-12-12", "date_to": "2026-12-20", "class_id": "cls_pottery", "only_bookable": "true"})
    session = r.json()["sessions"][0]
    body = {"session_id": session["session_id"], "seats": 1, "new_customer": {"full_name": "Kim Park", "email": "kim@example.com"}}
    ok = await flourish.post("/bookings", json=body)
    assert ok.status_code == 201 and ok.json()["booking"]["total_price"] == 70.0
    dup = await flourish.post("/bookings", json=body)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "duplicate_booking"
    too_many = await flourish.post("/bookings", json=dict(body, seats=3, new_customer={"full_name": "A B", "email": "ab@example.com"}))
    assert too_many.json()["error"]["code"] == "invalid_seat_count"


async def test_fault_injection(flourish):
    await flourish.post("/_admin/faults", json={"fail_next": 1, "status": 503})
    assert (await flourish.get("/classes")).status_code == 503
    assert (await flourish.get("/classes")).status_code == 200
