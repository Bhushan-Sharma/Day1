from datetime import datetime

import pytest

from booking_agent.config import Settings
from booking_agent.core.runtime import FixedClock
from booking_agent.factory import build_container
from booking_agent.llm.scripted import ScriptedLLM

# Thursday 10 Dec 2026, 08:00 business-local time. "Tomorrow" = Friday 11 Dec.
NOW = datetime(2026, 12, 10, 8, 0)


@pytest.fixture
def clock():
    return FixedClock(NOW)


@pytest.fixture
def llm():
    return ScriptedLLM()


@pytest.fixture
async def container(clock, llm):
    c = build_container(Settings(llm_provider="scripted"), llm=llm, clock=clock)
    yield c
    await c.aclose()


@pytest.fixture
def clinic_store(container):
    return container.mock_apps["clinic"].state.store


@pytest.fixture
def flourish_store(container):
    return container.mock_apps["flourish"].state.store


async def chat(container, session, text):
    return await container.agent.handle_message(session, text)
