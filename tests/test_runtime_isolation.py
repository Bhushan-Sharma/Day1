"""Runtime environment identification and strict separation of business tools/rules."""
import pytest

from booking_agent.core.runtime import RuntimeContext
from booking_agent.llm.scripted import call, say

from .conftest import chat

CLINIC_TOOLS = {
    "get_clinic_appointment_types", "get_clinic_providers", "get_clinic_availability", "get_patient_details",
    "prepare_clinic_appointment", "create_clinic_appointment", "get_clinic_booking_status",
}
FLOURISH_TOOLS = {
    "get_available_classes", "get_class_details", "get_class_availability", "get_customer_details",
    "prepare_flourish_booking", "create_flourish_booking", "get_flourish_booking_status",
}


def _names(container, session):
    return {t.name for t in container.agent.registry.specs_for(session)}


def test_runtime_context_validation():
    with pytest.raises(ValueError):
        RuntimeContext("hotel")
    locked = RuntimeContext("clinic")
    assert locked.locked and locked.active_environment == "clinic"
    with pytest.raises(PermissionError):
        locked.switch_to("flourish")
    auto = RuntimeContext("auto")
    assert auto.active_environment is None and auto.can_switch()


async def test_locked_environments_expose_only_their_tools(container):
    clinic = container.sessions.create("clinic")
    flourish = container.sessions.create("flourish")
    assert _names(container, clinic) == CLINIC_TOOLS
    assert _names(container, flourish) == FLOURISH_TOOLS


async def test_auto_mode_exposes_no_business_tools_until_selected(container):
    session = container.sessions.create("auto")
    assert _names(container, session) == {"select_business_context"}
    session.runtime.switch_to("clinic")
    assert _names(container, session) == CLINIC_TOOLS | {"select_business_context"}


async def test_cross_environment_tool_call_is_refused(container, llm, flourish_store):
    session = container.sessions.create("clinic")
    llm.add(
        call("get_available_classes"),  # LLM tries a Flourish tool inside the clinic app
        say("I can only help with clinic appointments here."),
    )
    reply = await chat(container, session, "Book two seats for the cooking class")
    assert reply.tool_calls[0]["result"]["error"]["code"] == "tool_not_available"
    assert session.last_intent["business_hint"] == "flourish"
    assert "active environment is 'clinic'" in session.last_intent["note"]


async def test_locked_environment_cannot_be_switched_by_tool(container, llm):
    session = container.sessions.create("flourish")
    llm.add(call("select_business_context", business="clinic"), say("Not available here."))
    reply = await chat(container, session, "switch to clinic")
    assert reply.tool_calls[0]["result"]["error"]["code"] == "tool_not_available"
    assert session.runtime.active_environment == "flourish"


async def test_switching_business_discards_unconfirmed_booking(container, llm):
    session = container.sessions.create("auto")
    llm.add(
        call("select_business_context", business="flourish"),
        call("prepare_flourish_booking", session_id="cls_yoga_202612120700", seats=1,
             new_customer={"full_name": "Kim Park", "email": "kim@example.com"}, participants_meet_min_age=True),
        say("Summary... confirm?"),
    )
    await chat(container, session, "Sunrise yoga Saturday, Kim Park kim@example.com")
    assert session.pending is not None and session.pending.environment == "flourish"

    llm.add(call("select_business_context", business="clinic"), say("Switched to clinic; the class booking was not made."))
    reply = await chat(container, session, "Actually I need to see a doctor instead")
    assert reply.tool_calls[0]["result"]["data"]["discarded_unconfirmed_booking"]["class"] == "Sunrise Yoga"
    assert session.pending is None
    assert session.runtime.active_environment == "clinic"


async def test_system_prompt_uses_only_active_playbook(container, llm):
    session = container.sessions.create("clinic")
    llm.add(say("Hello!"))
    await chat(container, session, "hi")
    system = llm.calls[-1]["system"]
    assert "Clinic Playbook" in system and "Flourish Playbook" not in system
    assert "ONLY the 'clinic' business" in system


async def test_turn_context_has_calendar_with_weekend(container, llm):
    # Fixed clock in conftest: Thursday 2026-12-10
    session = container.sessions.create("flourish")
    llm.add(say("Hi"))
    await chat(container, session, "classes this weekend?")
    ctx = session.history[0].context
    assert "Fri 2026-12-11 (tomorrow)" in ctx
    assert "this weekend = Sat 2026-12-12 to Sun 2026-12-13" in ctx
    assert "next weekend = Sat 2026-12-19 to Sun 2026-12-20" in ctx
