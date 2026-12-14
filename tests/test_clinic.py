"""Clinic scenarios (required tests 1, 4, 5, 6 + safety properties)."""
from __future__ import annotations

import pytest

import graph
from tests.conftest import Chat, count, rows
from tools import run_tool
from tools.base import INVALID_INPUT, VALIDATION_FAILED, fail, faults


def book_until_confirmation(chat: Chat):
    chat.say("I want to book a dental cleaning appointment.")
    chat.say("Tomorrow")
    return chat.say("Morning")


# ---------------------------------------------------------------- TEST 1
def test_1_dental_cleaning_end_to_end(clinic):
    r = clinic.say("I want to book a dental cleaning appointment.")
    assert "date" in r.text.lower()                       # asks the date, not name/phone (known from context)
    assert "name" not in r.text.lower()
    r = clinic.say("Tomorrow")
    assert "time" in r.text.lower()
    r = clinic.say("Morning")
    assert r.stage == "awaiting_confirmation" and "confirm" in r.text.lower()
    assert "Alice Johnson" in r.text                      # patient came from application context
    assert count("appointments") == 0                     # NOTHING booked before explicit confirmation

    r = clinic.say("Yes")
    assert r.booking_status == "confirmed" and r.stage == "completed"
    assert r.booking["appointment_id"] in r.text
    appts = rows("SELECT * FROM appointments")
    assert len(appts) == 1 and appts[0]["status"] == "confirmed" and appts[0]["patient_id"] == "P001"
    assert rows("SELECT is_booked FROM slots WHERE id = ?", (appts[0]["slot_id"],))[0]["is_booked"] == 1


def test_1_anonymous_patient_is_collected_and_registered(agent):
    chat = Chat(agent, "clinic")
    r = chat.say("I want to book a dental cleaning appointment.")
    assert "name" in r.text.lower() and "phone" in r.text.lower()
    chat.say("My name is Jane Doe and my phone is 555-123-4567")
    chat.say("tomorrow")
    r = chat.say("afternoon")
    assert r.stage == "awaiting_confirmation" and "Jane Doe" in r.text
    r = chat.say("yes")
    assert r.booking_status == "confirmed"
    assert count("patients", "name = 'Jane Doe'") == 1 and count("appointments") == 1


def test_does_not_ask_for_what_it_already_knows(clinic):
    r = clinic.say("Book a dental cleaning tomorrow morning please")
    assert r.stage == "awaiting_confirmation"             # service, date, time, patient all known -> straight to proposal


# ---------------------------------------------------------------- TEST 4
def test_4_unavailable_slot_suggests_alternatives(clinic):
    day = "2026-12-14"
    from database import db
    with db.connection() as conn:
        conn.execute("UPDATE slots SET is_booked = 0 WHERE date = ?", (day,))
        conn.execute("UPDATE slots SET is_booked = 1 WHERE date = ? AND time = '10:00'", (day,))
    r = clinic.say(f"I need a dental cleaning on {day} at 10:00")
    assert "isn't available" in r.text
    assert "9:30 AM" in r.text and "10:30 AM" in r.text           # nearby alternatives offered
    assert count("appointments") == 0 and r.stage == "collecting"

    r = clinic.say("10:30")
    assert r.stage == "awaiting_confirmation" and "10:30 AM" in r.text
    r = clinic.say("yes")
    assert r.booking_status == "confirmed"
    assert rows("SELECT time FROM appointments")[0]["time"] == "10:30"


def test_4_fully_booked_day_offers_next_available_days(clinic):
    from database import db
    with db.connection() as conn:
        conn.execute("UPDATE slots SET is_booked = 1 WHERE date = '2026-12-14'")
    r = clinic.say("dental cleaning on 2026-12-14 in the morning")
    assert "isn't available" in r.text and "15 Dec 2026" in r.text   # next day with free slots is suggested
    assert count("appointments") == 0


def test_slot_taken_between_proposal_and_confirmation(clinic):
    r = book_until_confirmation(clinic)
    slot_id = clinic.agent.get_state(clinic.thread)["results"]["selected_slot"]["slot_id"]
    # someone else grabs exactly that slot while the user is thinking
    res = run_tool("clinic", "book_appointment", {"patient_id": "P002", "slot_id": slot_id,
                                                    "service": "dental_cleaning", "idempotency_key": "someone-else-1"})
    assert res["ok"]
    r = clinic.say("yes")
    assert "just taken" in r.text
    assert count("appointments") == 1                    # only the other patient's booking exists
    assert r.stage == "awaiting_confirmation"            # a fresh proposal for another slot is waiting
    r = clinic.say("yes")
    assert r.booking_status == "confirmed" and count("appointments") == 2
    slots = [a["slot_id"] for a in rows("SELECT slot_id FROM appointments")]
    assert len(set(slots)) == 2                          # never double-booked


# ---------------------------------------------------------------- TEST 5
def test_5_transient_error_is_retried_and_succeeds_once(clinic):
    book_until_confirmation(clinic)
    faults.fail_next("book_appointment", times=1)
    r = clinic.say("yes")
    assert r.booking_status == "confirmed"
    assert faults.calls["book_appointment"] == 2          # one failure + one retry
    assert count("appointments") == 1


def test_5_failure_after_commit_never_duplicates(clinic):
    book_until_confirmation(clinic)
    faults.fail_next("book_appointment", times=1, phase="after_commit")   # saved, but the response is "lost"
    r = clinic.say("yes")
    assert r.booking_status == "confirmed"
    assert faults.calls["book_appointment"] == 2
    assert count("appointments") == 1                     # retry reused the idempotency key


def test_5_retries_exhausted_reports_failure_honestly(clinic):
    book_until_confirmation(clinic)
    faults.fail_next("book_appointment", times=10)
    r = clinic.say("yes")
    assert faults.calls["book_appointment"] == 3          # 1 try + max 2 retries
    assert r.booking_status == "failed" and r.booking is None
    assert "nothing was booked" in r.text and "✅" not in r.text
    assert count("appointments") == 0
    assert clinic.say("yes").booking_status == "failed"   # a stray "yes" cannot resurrect it
    assert count("appointments") == 0


def test_5_invalid_input_is_not_retried(clinic, monkeypatch):
    real = graph.run_tool
    calls = []

    def fake(domain, name, args):
        if name == "get_available_doctors":
            calls.append(name)
            return fail(INVALID_INPUT, "That service isn't offered.", field="service")
        return real(domain, name, args)

    monkeypatch.setattr(graph, "run_tool", fake)
    r = clinic.say("I want to book a dental cleaning appointment.")
    assert len(calls) == 1                                # no retry
    assert "isn't offered" in r.text and "type of appointment" in r.text   # asks again instead
    assert count("appointments") == 0


def test_invalid_user_values_are_rejected_before_any_tool_call(clinic):
    r = clinic.say("book a dental cleaning")
    r = clinic.say("sometime soon")
    assert "couldn't understand the date" in r.text
    r = clinic.say("2020-01-01")
    assert "in the past" in r.text
    assert faults.calls["get_available_slots"] == 0


def test_never_claims_success_if_database_verification_fails(clinic, monkeypatch):
    book_until_confirmation(clinic)
    real = graph.run_tool

    def fake(domain, name, args):
        if name == "validate_appointment":
            return fail(VALIDATION_FAILED, "verification failed", problems=["slot is not marked as booked"],
                        appointment_id="APT-X")
        return real(domain, name, args)

    monkeypatch.setattr(graph, "run_tool", fake)
    r = clinic.say("yes")
    assert r.booking_status == "failed" and r.booking is None
    assert "✅" not in r.text and "could not verify" in r.text


# ---------------------------------------------------------------- TEST 6
def test_6_changing_mind_cancels_without_booking(clinic):
    book_until_confirmation(clinic)
    r = clinic.say("no, never mind")
    assert r.booking_status == "cancelled" and "Nothing was booked" in r.text
    assert count("appointments") == 0
    r = clinic.say("yes")                                  # late "yes" must not revive the cancelled request
    assert count("appointments") == 0 and "nothing" in r.text.lower()


def test_changing_details_at_confirmation_replaces_the_proposal(clinic):
    book_until_confirmation(clinic)
    r = clinic.say("actually make it afternoon")
    assert r.stage == "awaiting_confirmation" and "PM" in r.text
    assert count("appointments") == 0
    r = clinic.say("yes")
    assert r.booking_status == "confirmed"
    assert int(rows("SELECT time FROM appointments")[0]["time"][:2]) >= 12


def test_yes_with_nothing_pending_never_books(agent):
    r = Chat(agent, "clinic", "P001").say("yes")
    assert count("appointments") == 0 and r.booking_status == "none"


def test_repeated_yes_after_success_does_not_duplicate(clinic):
    book_until_confirmation(clinic)
    clinic.say("yes")
    clinic.say("yes")
    clinic.say("yes")
    assert count("appointments") == 1


def test_second_booking_in_same_conversation(clinic):
    book_until_confirmation(clinic)
    clinic.say("yes")
    r = clinic.say("I also need an eye exam")
    assert "date" in r.text.lower() and "name" not in r.text.lower()
    clinic.say("tomorrow")
    clinic.say("morning")
    r = clinic.say("yes")
    assert r.booking_status == "confirmed" and count("appointments") == 2


# ---------------------------------------------------------------- tools
def test_book_tool_is_idempotent():
    slot = run_tool("clinic", "get_available_slots", {"service": "dental_cleaning", "date": "2026-12-12"})["data"]["slots"][0]
    args = {"patient_id": "P001", "slot_id": slot["slot_id"], "service": "dental_cleaning", "idempotency_key": "same-key-123"}
    a, b = run_tool("clinic", "book_appointment", args), run_tool("clinic", "book_appointment", args)
    assert a["ok"] and b["ok"] and b["data"]["duplicate"] is True
    assert a["data"]["appointment"]["appointment_id"] == b["data"]["appointment"]["appointment_id"]
    assert count("appointments") == 1


def test_tool_validation_errors_are_invalid_input():
    res = run_tool("clinic", "get_patient_details", {"phone": "abc"})
    assert not res["ok"] and res["error"]["type"] == "invalid_input"
    res = run_tool("clinic", "get_available_slots", {"service": "haircut", "date": "2026-12-12"})
    assert res["error"]["type"] == "invalid_input" and "dental_cleaning" in res["error"]["details"]["valid_values"]


def test_clinic_tools_cannot_be_called_from_florist_domain():
    res = run_tool("florist", "book_appointment", {})
    assert not res["ok"]


@pytest.mark.parametrize("msg", ["hmm let me think about it", "what is the fee?", "ok but is the doctor any good", "maybe"])
def test_only_an_explicit_yes_confirms(clinic, msg):
    book_until_confirmation(clinic)
    r = clinic.say(msg)
    assert count("appointments") == 0
    assert r.stage == "awaiting_confirmation" and "confirm" in r.text.lower()   # still waiting, asks again
