"""End-to-end Flourish conversations (scripted LLM decisions, real tools and mock backend)."""
from booking_agent.llm.scripted import call, last_tool_result, say

from .conftest import chat


def _sessions(m):
    return last_tool_result(m, "get_class_availability")["data"]["sessions"]


def _pending_id(m):
    return last_tool_result(m, "prepare_flourish_booking")["data"]["pending_booking_id"]


async def test_auto_mode_clarifies_then_books_two_cooking_seats(container, llm, flourish_store):
    session = container.sessions.create("auto")

    # Turn 1: ambiguous - "appointment" could be either business. The agent must ask, not guess.
    llm.add(say("Are you looking to book a clinic appointment or a Flourish class?"))
    r1 = await chat(container, session, "I want to book an appointment.")
    assert r1.tool_calls == []
    assert llm.calls[-1]["tools"] == ["select_business_context"]  # no business tools exposed yet
    assert session.last_intent["business_hint"] is None

    # Turn 2: user picks Flourish; "the cooking class" matches two classes -> ask which.
    llm.add(
        call("select_business_context", business="flourish"),
        call("get_available_classes", name_query="cooking"),
        say("We have Italian Cooking Basics and Sourdough Bread Workshop. Which one?"),
    )
    r2 = await chat(container, session, "A Flourish class - two seats for the cooking class this weekend.")
    assert session.runtime.active_environment == "flourish"
    classes = r2.tool_calls[1]["result"]
    assert {c["id"] for c in classes["data"]} == {"cls_italian", "cls_sourdough"}
    assert "Several classes match" in classes["note"]
    assert "get_class_availability" in llm.calls[-1]["tools"]
    assert not any(t.startswith("get_clinic") for t in llm.calls[-1]["tools"])

    # Turn 3: real sessions with >= 2 seats.
    llm.add(
        call("get_class_availability", date="2026-12-12", date_to="2026-12-20", class_id="cls_italian", min_seats=2),
        lambda s, m, t: say("Options: " + ", ".join(x["start"] for x in _sessions(m))),
    )
    r3 = await chat(container, session, "Italian please")
    sessions = r3.tool_calls[0]["result"]["data"]["sessions"]
    assert sessions and all(x["seats_left"] >= 2 and x["bookable"] for x in sessions)

    # Turn 4: existing customer, age confirmed -> summary.
    llm.add(
        call("get_customer_details", email="alex.morgan@example.com"),
        lambda s, m, t: call(
            "prepare_flourish_booking",
            session_id=_sessions(m)[0]["session_id"],
            seats=2,
            customer_id=last_tool_result(m, "get_customer_details")["data"]["customer_id"],
            participants_meet_min_age=True,
        ),
        lambda s, m, t: say(f"Summary: {last_tool_result(m)['data']['summary']}. Shall I place this booking?"),
    )
    r4 = await chat(container, session, "The first one. My email is alex.morgan@example.com, we're both adults.")
    prep = r4.tool_calls[1]["result"]
    assert prep["ok"], prep
    assert prep["data"]["summary"]["price"].endswith("130.00 USD")
    assert flourish_store.bookings == {}

    # Turn 5: explicit yes -> real booking.
    llm.add(
        lambda s, m, t: call("create_flourish_booking", pending_booking_id=_pending_id(m)),
        lambda s, m, t: say(f"Booked: {last_tool_result(m)['data']['id']}"),
    )
    r5 = await chat(container, session, "Yes, go ahead")
    booking = r5.tool_calls[0]["result"]["data"]
    assert booking["id"] in r5.text
    assert flourish_store.bookings[booking["id"]]["seats"] == 2
    assert booking["total_price"] == 130.0


async def test_insufficient_seats_offers_alternatives(container, llm, flourish_store):
    session = container.sessions.create("flourish")
    llm.add(
        call("get_class_availability", date="2026-12-12", date_to="2026-12-20", class_id="cls_pottery", min_seats=2),
        say("..."),
    )
    r1 = await chat(container, session, "pottery for two")
    target = r1.tool_calls[0]["result"]["data"]["sessions"][0]
    # Seats get sold to others until only one remains.
    flourish_store.seats_taken[target["session_id"]] = 5  # capacity 6

    llm.add(
        call(
            "prepare_flourish_booking",
            session_id=target["session_id"],
            seats=2,
            new_customer={"full_name": "Kim Park", "email": "kim@example.com"},
            participants_meet_min_age=True,
        ),
        say("Only one seat left there; here are other sessions."),
    )
    r2 = await chat(container, session, "first one, Kim Park kim@example.com, adults")
    err = r2.tool_calls[0]["result"]
    assert err["error"]["code"] == "insufficient_seats" and err["seats_left"] == 1
    assert all(a["seats_left"] >= 2 for a in err["alternative_sessions"])
    assert session.pending is None


async def test_seat_limit_and_age_rules(container, llm):
    session = container.sessions.create("flourish")
    llm.add(
        call("get_class_availability", date="2026-12-12", date_to="2026-12-20", class_id="cls_pottery"),
        lambda s, m, t: call(
            "prepare_flourish_booking",
            session_id=_sessions(m)[0]["session_id"],
            seats=3,  # pottery allows max 2 per booking
            new_customer={"full_name": "Kim Park", "email": "kim@example.com"},
            participants_meet_min_age=True,
        ),
        lambda s, m, t: call(
            "prepare_flourish_booking",
            session_id=_sessions(m)[0]["session_id"],
            seats=1,
            new_customer={"full_name": "Kim Park", "email": "kim@example.com"},
            participants_meet_min_age=False,
        ),
        say("..."),
    )
    reply = await chat(container, session, "pottery")
    assert "At most 2 seats" in reply.tool_calls[1]["result"]["error"]["message"]
    assert reply.tool_calls[2]["result"]["error"]["code"] == "participant_age_not_eligible"


async def test_missing_customer_and_age_are_requested(container, llm):
    session = container.sessions.create("flourish")
    llm.add(call("prepare_flourish_booking", session_id="cls_yoga_202612120700", seats=1), say("..."))
    reply = await chat(container, session, "yoga saturday")
    err = reply.tool_calls[0]["result"]
    assert err["error"]["code"] == "missing_or_invalid_information"
    assert any("customer" in f for f in err["missing_fields"])
    assert any("participants_meet_min_age" in f for f in err["missing_fields"])


async def test_backend_rejects_duplicate_booking_for_same_customer(container, llm, flourish_store):
    session = container.sessions.create("flourish")
    llm.add(
        call("get_class_availability", date="2026-12-12", date_to="2026-12-20", class_id="cls_yoga"),
        call("get_customer_details", email="alex.morgan@example.com"),
        lambda s, m, t: call("prepare_flourish_booking", session_id=_sessions(m)[0]["session_id"], seats=1,
                             customer_id="cus_2001", participants_meet_min_age=True),
        say("confirm?"),
    )
    await chat(container, session, "yoga, alex.morgan@example.com")
    llm.add(lambda s, m, t: call("create_flourish_booking", pending_booking_id=_pending_id(m)), say("booked"))
    await chat(container, session, "yes")

    # Same customer, same session, new prepare (different notes => different idempotency key).
    llm.add(
        lambda s, m, t: call("prepare_flourish_booking", session_id=_sessions(m)[0]["session_id"], seats=1,
                             customer_id="cus_2001", participants_meet_min_age=True, notes="again"),
        say("confirm?"),
    )
    await chat(container, session, "book it again")
    llm.add(lambda s, m, t: call("create_flourish_booking", pending_booking_id=_pending_id(m)), say("already booked"))
    reply = await chat(container, session, "yes")
    assert reply.tool_calls[0]["result"]["error"]["code"] == "duplicate_booking"
    assert len(flourish_store.bookings) == 1


async def test_past_dates_rejected(container, llm):
    session = container.sessions.create("flourish")
    llm.add(call("get_class_availability", date="2026-12-01"), say("That date has passed."))
    reply = await chat(container, session, "classes on Dec 1")
    assert reply.tool_calls[0]["result"]["error"]["code"] == "date_in_past"
