"""Optional live test against a real LLM. Costs a few cents; off by default.

    RUN_LIVE_LLM_TESTS=1 pytest tests/test_live_llm.py -s          # Claude (default)
    RUN_LIVE_LLM_TESTS=1 LLM_PROVIDER=openai pytest tests/test_live_llm.py -s

Asserts behaviour, not wording: the agent must not book before the user says yes,
and must book exactly once afterwards, with a booking id from the backend.
"""
import os

import pytest

from booking_agent.config import Settings
from booking_agent.factory import build_container

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("RUN_LIVE_LLM_TESTS") != "1", reason="set RUN_LIVE_LLM_TESTS=1 to run"),
]


async def _talk(container, session, text):
    reply = await container.agent.handle_message(session, text)
    print(f"\nUSER: {text}\nTOOLS: {[c['name'] for c in reply.tool_calls]}\nAGENT: {reply.text}")
    return reply


async def test_live_clinic_booking(clock):
    container = build_container(Settings.from_env(), clock=clock)
    store = container.mock_apps["clinic"].state.store
    session = container.sessions.create("clinic")
    try:
        await _talk(container, session, "I want to book a general consultation with Dr. Smith tomorrow.")
        await _talk(container, session, "The earliest available time works.")
        await _talk(container, session, "I'm a new patient: Sam Rivera, born 4 March 1990, phone 555-201-3344. No particular reason.")
        assert store.appointments == {}, "booked before confirmation"
        if session.pending is None:  # model asked one more question
            await _talk(container, session, "That's all the details. Please prepare the booking.")
        assert session.pending is not None
        reply = await _talk(container, session, "Yes")
        assert len(store.appointments) == 1
        (appointment_id,) = store.appointments
        assert appointment_id in reply.text
    finally:
        await container.aclose()


async def test_live_auto_mode_asks_for_business(clock):
    container = build_container(Settings.from_env(), clock=clock)
    session = container.sessions.create("auto")
    try:
        reply = await _talk(container, session, "I want to book an appointment.")
        assert session.runtime.active_environment is None
        assert all(c["name"] == "select_business_context" for c in reply.tool_calls) is True
        assert "?" in reply.text
    finally:
        await container.aclose()
