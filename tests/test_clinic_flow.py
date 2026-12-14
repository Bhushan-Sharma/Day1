"""End-to-end clinic conversations: scripted LLM decisions, REAL tools, guards and mock backend.

The scripted LLM reads actual tool results (e.g. picks the first slot the backend
returned), so these tests exercise the full agent pipeline without an API key.
"""
from booking_agent.llm.scripted import call, last_tool_result, say

from .conftest import chat

NEW_PATIENT = {"full_name": "Sam Rivera", "date_of_birth": "1990-03-04", "phone": "555-201-3344"}


def _all_slots(messages):
    return last_tool_result(messages, "get_clinic_availability")["data"]["slots"]


def _first_slot(messages):
    return _all_slots(messages)[0]


def _pending_id(messages):
    return last_tool_result(messages, "prepare_clinic_appointment")["data"]["pending_booking_id"]


def _prepare_first_slot(system, messages, tools):
    slot = _first_slot(messages)
    return call(
        "prepare_clinic_appointment",
        provider_id=slot["provider_id"],
        appointment_type_id="general_consultation",
        start=slot["start"],
        new_patient=NEW_PATIENT,
    )


async def _reach_summary(container, llm, session):
    """Turns 1-3 of the spec's example conversation, ending with a summary awaiting confirmation."""
    llm.add(
        call("get_clinic_providers", name_query="Smith"),
        say("Dr. John Smith is available for general consultations. What date would you prefer?"),
    )
    r1 = await chat(container, session, "I want to book an appointment with Dr. Smith.")
    assert r1.tool_calls[0]["result"]["data"][0]["id"] == "prov_smith"

    llm.add(
        call("get_clinic_availability", appointment_type_id="general_consultation", date="2026-12-11", provider_id="prov_smith"),
        lambda s, m, t: say("Available: " + ", ".join(x["start"] for x in _all_slots(m))),
    )
    r2 = await chat(container, session, "Tomorrow please, a general consultation.")
    slots = r2.tool_calls[0]["result"]["data"]["slots"]
    assert slots and all(s["provider_id"] == "prov_smith" and s["start"].startswith("2026-12-11") for s in slots)

    llm.add(_prepare_first_slot, lambda s, m, t: say(f"Summary: {last_tool_result(m)['data']['summary']}. Shall I book it?"))
    r3 = await chat(container, session, "The first one. I'm new: Sam Rivera, born 1990-03-04, phone 555-201-3344.")
    assert r3.tool_calls[0]["ok"], r3.tool_calls[0]["result"]
    assert session.pending is not None
    return slots[0]


async def test_full_clinic_booking_after_explicit_confirmation(container, llm, clinic_store):
    session = container.sessions.create("clinic")
    slot = await _reach_summary(container, llm, session)
    assert clinic_store.appointments == {}  # nothing booked before confirmation

    llm.add(
        lambda s, m, t: call("create_clinic_appointment", pending_booking_id=_pending_id(m)),
        lambda s, m, t: say(f"Booked! Your appointment id is {last_tool_result(m)['data']['id']}."),
    )
    reply = await chat(container, session, "Yes")
    result = reply.tool_calls[0]["result"]
    assert result["ok"] is True
    appointment_id = result["data"]["id"]
    assert appointment_id in reply.text
    stored = clinic_store.appointments[appointment_id]
    assert stored["start"] == slot["start"] and stored["provider_id"] == "prov_smith"
    assert stored["patient_name"] == "Sam Rivera"
    assert session.pending is None and len(session.bookings()) == 1


async def test_booking_blocked_without_confirmation_in_same_turn(container, llm, clinic_store):
    session = container.sessions.create("clinic")
    llm.add(
        call("get_clinic_availability", appointment_type_id="general_consultation", date="2026-12-11"),
        _prepare_first_slot,
        # A misbehaving model tries to book immediately - the guard must refuse.
        lambda s, m, t: call("create_clinic_appointment", pending_booking_id=_pending_id(m)),
        say("Please confirm the summary."),
    )
    reply = await chat(container, session, "Book me any general consultation tomorrow. Sam Rivera, 1990-03-04, 555-201-3344")
    create = reply.tool_calls[-1]
    assert create["name"] == "create_clinic_appointment"
    assert create["ok"] is False and create["result"]["error"]["code"] == "confirmation_required"
    assert clinic_store.appointments == {}


async def test_hedged_yes_is_not_confirmation(container, llm, clinic_store):
    session = container.sessions.create("clinic")
    await _reach_summary(container, llm, session)
    llm.add(
        lambda s, m, t: call("create_clinic_appointment", pending_booking_id=_pending_id(m)),
        say("Sure - which time would you prefer instead?"),
    )
    reply = await chat(container, session, "Yes but can we change it to 2pm instead?")
    assert reply.tool_calls[0]["result"]["error"]["code"] == "confirmation_required"
    assert clinic_store.appointments == {}


async def test_slot_taken_before_commit_returns_fresh_alternatives(container, llm, clinic_store):
    session = container.sessions.create("clinic")
    slot = await _reach_summary(container, llm, session)
    # Another patient grabs the slot between summary and confirmation.
    clinic_store.booked_slots[(slot["provider_id"], slot["start"] + ":00")] = "someone-else"

    llm.add(
        lambda s, m, t: call("create_clinic_appointment", pending_booking_id=_pending_id(m)),
        say("Sorry, that slot was just taken. Here are other times..."),
    )
    reply = await chat(container, session, "yes please")
    result = reply.tool_calls[0]["result"]
    assert result["ok"] is False and result["error"]["code"] == "slot_unavailable"
    assert result["alternative_slots"] and all(a["start"] != slot["start"] for a in result["alternative_slots"])
    assert session.pending is None
    assert clinic_store.appointments == {}


async def test_duplicate_confirmation_does_not_double_book(container, llm, clinic_store):
    session = container.sessions.create("clinic")
    await _reach_summary(container, llm, session)
    llm.add(
        lambda s, m, t: call("create_clinic_appointment", pending_booking_id=_pending_id(m)),
        say("Booked."),
    )
    await chat(container, session, "yes")
    llm.add(
        lambda s, m, t: call("create_clinic_appointment", pending_booking_id=_pending_id(m)),
        say("That appointment is already booked."),
    )
    reply = await chat(container, session, "yes, book it")
    assert reply.tool_calls[0]["result"]["duplicate_request"] is True
    assert len(clinic_store.appointments) == 1


async def test_missing_information_is_reported_precisely(container, llm):
    session = container.sessions.create("clinic")
    llm.add(
        call("prepare_clinic_appointment", provider_id="prov_smith", appointment_type_id="general_consultation",
             new_patient={"full_name": "Sam", "date_of_birth": "2099-01-01", "phone": "12"}),
        say("I need a few more details."),
    )
    reply = await chat(container, session, "Book Dr Smith for me")
    err = reply.tool_calls[0]["result"]
    assert err["error"]["code"] == "missing_or_invalid_information"
    assert "start" in err["missing_fields"]
    joined = " ".join(err["validation_errors"])
    assert "full_name" in joined and "date_of_birth" in joined and "phone" in joined


async def test_unavailable_slot_rejected_at_prepare_with_alternatives(container, llm, clinic_store):
    session = container.sessions.create("clinic")
    taken = next(k for k, v in clinic_store.booked_slots.items() if k[0] == "prov_smith" and k[1].startswith("2026-12-11"))
    llm.add(
        call("prepare_clinic_appointment", provider_id="prov_smith", appointment_type_id="general_consultation",
             start=taken[1][:16], new_patient=NEW_PATIENT),
        say("That time is taken."),
    )
    reply = await chat(container, session, "Dr Smith tomorrow at that time")
    result = reply.tool_calls[0]["result"]
    assert result["error"]["code"] == "slot_unavailable"
    assert result["alternative_slots"]


async def test_pediatric_age_rule(container, llm):
    session = container.sessions.create("clinic")
    llm.add(
        call("get_clinic_availability", appointment_type_id="pediatric_checkup", date="2026-12-11"),
        lambda s, m, t: call(
            "prepare_clinic_appointment",
            provider_id="prov_patel",
            appointment_type_id="pediatric_checkup",
            start=_all_slots(m)[0]["start"],
            new_patient=NEW_PATIENT,  # adult
        ),
        say("Pediatric check-ups are only for under-18s."),
    )
    reply = await chat(container, session, "pediatric checkup for me tomorrow")
    assert reply.tool_calls[1]["result"]["error"]["code"] == "patient_age_not_eligible"


async def test_existing_patient_lookup_and_booking(container, llm, clinic_store):
    session = container.sessions.create("clinic")
    llm.add(
        call("get_patient_details", date_of_birth="1985-04-12", phone="(555) 123-4567"),
        call("get_clinic_availability", appointment_type_id="follow_up", date="2026-12-11", provider_id="prov_smith"),
        lambda s, m, t: call(
            "prepare_clinic_appointment",
            provider_id="prov_smith",
            appointment_type_id="follow_up",
            start=_all_slots(m)[0]["start"],
            patient_id=last_tool_result(m, "get_patient_details")["data"]["patient_id"],
        ),
        say("Summary ... confirm?"),
    )
    reply = await chat(container, session, "Follow-up with Dr Smith tomorrow, I'm Jane Doe, DOB 1985-04-12, 555 123 4567")
    assert reply.tool_calls[0]["result"]["data"]["patient_id"] == "pat_1001"
    assert reply.tool_calls[2]["ok"], reply.tool_calls[2]["result"]
    llm.add(lambda s, m, t: call("create_clinic_appointment", pending_booking_id=_pending_id(m)), say("Done"))
    await chat(container, session, "Yes, confirm")
    (appt,) = clinic_store.appointments.values()
    assert appt["patient_id"] == "pat_1001"


async def test_backend_outage_is_reported_as_retryable(container, llm):
    session = container.sessions.create("clinic")
    container.mock_apps["clinic"].state.faults.fail_next = 1
    container.mock_apps["clinic"].state.faults.status = 503
    llm.add(call("get_clinic_appointment_types"), say("The clinic system is temporarily unavailable."))
    reply = await chat(container, session, "What appointment types do you have?")
    err = reply.tool_calls[0]["result"]["error"]
    assert err["code"] == "backend_unavailable" and err["retryable"] is True


async def test_user_cancels_before_confirmation(container, llm, clinic_store):
    session = container.sessions.create("clinic")
    await _reach_summary(container, llm, session)
    llm.add(call("discard_pending_booking"), say("No problem - nothing was booked."))
    reply = await chat(container, session, "Actually, cancel that.")
    assert reply.tool_calls[0]["ok"] and session.pending is None
    assert clinic_store.appointments == {}


async def test_status_lookup(container, llm):
    session = container.sessions.create("clinic")
    llm.add(call("get_clinic_booking_status", appointment_id="APT-NOPE"), say("I couldn't find that appointment."))
    reply = await chat(container, session, "status of APT-NOPE?")
    assert reply.tool_calls[0]["result"]["error"]["code"] == "appointment_not_found"
