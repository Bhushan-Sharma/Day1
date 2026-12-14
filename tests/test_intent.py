"""Intent detection, runtime-environment handling and the LLM structured-output pipeline."""
from __future__ import annotations

import os

import pytest
from langchain_core.runnables import RunnableLambda

from agent import BookingAgent
from config import get_settings
from intent import LLMIntentDetector, RuleBasedIntentDetector, get_intent_detector
from llm import get_chat_model
from state import IntentResult
from tests.conftest import Chat, count
from tools.base import faults

CTX = {"today": "2026-12-11", "environment": "unknown"}


# ------------------------------------------------ rule-based (offline) detector
def test_spec_example_dental_cleaning():
    r = RuleBasedIntentDetector().detect("I want to book a dental cleaning appointment.", CTX)
    assert (r.intent, r.domain, r.service) == ("book_appointment", "clinic", "dental_cleaning")


def test_spec_example_red_roses():
    r = RuleBasedIntentDetector().detect("I want to order 20 red roses.", CTX)
    assert (r.intent, r.domain, r.product, r.quantity) == ("place_order", "florist", "red_roses", 20)


def test_spec_example_vague_booking():
    r = RuleBasedIntentDetector().detect("I want to make a booking.", CTX)
    assert r.intent == "book_appointment" and r.domain == "unknown" and r.service is None


def test_relative_dates_and_times():
    d = RuleBasedIntentDetector()
    r = d.detect("next monday afternoon", {**CTX, "environment": "clinic"})
    assert r.date == "2026-12-14" and r.time_preference == "afternoon"
    assert d.detect("at 3pm on Dec 20", {**CTX, "environment": "clinic"}).time_preference == "15:00"


# ---------------------------------------------------------------- TEST 3
def test_3_vague_booking_without_environment_asks_for_clarification(agent):
    chat = Chat(agent, None)
    r = chat.say("I want to make a booking.")
    assert "clinic appointment" in r.text and "ordering flowers" in r.text
    assert r.stage == "idle" and r.domain == "unknown"
    assert sum(faults.calls.values()) == 0 and count("appointments") == 0   # no tool was touched
    r = chat.say("I want to order 20 red roses")                           # answer resolves the domain
    assert r.domain == "florist" and "name" in r.text.lower()


def test_vague_booking_with_clinic_environment_does_not_ask_which_domain(clinic):
    r = clinic.say("I want to make a booking.")
    assert "type of appointment" in r.text


# ------------------------------------------- environment is explicit, not guessed
def test_runtime_environment_wins_over_message_content(clinic):
    r = clinic.say("I want to order 20 red roses.")
    assert "can only help with clinic" in r.text
    assert r.domain == "clinic" and not r.state["slots"]


def test_switching_environment_resets_the_conversation(agent):
    c = Chat(agent, "clinic", "P001")
    c.say("book a dental cleaning tomorrow morning")
    c.environment, c.user_id = "florist", "C001"
    r = c.say("I want to order 20 red roses.")
    assert r.domain == "florist" and "delivery address" in r.text
    assert "service" not in r.state["slots"]


def test_greeting_gets_domain_specific_help(clinic, florist):
    assert "clinic booking assistant" in clinic.say("hello").text
    assert "florist ordering assistant" in florist.say("hi").text


# ---------------------------------------- LLM structured-output pipeline (fake model)
class FakeChatModel:
    """Stands in for ChatAnthropic: records prompts and returns a canned IntentResult."""

    def __init__(self, result=None, fail=False):
        self.result, self.fail, self.seen, self.methods = result, fail, [], []

    def with_structured_output(self, schema, method=None, **kw):
        assert schema is IntentResult
        self.methods.append(method)

        def run(messages):
            self.seen.append(messages)
            if self.fail:
                raise RuntimeError("API down")
            return self.result

        return RunnableLambda(run)


def test_llm_detector_uses_structured_output_and_sends_context():
    model = FakeChatModel(IntentResult(intent="place_order", domain="florist", product="red_roses", quantity=20))
    r = LLMIntentDetector(model).detect("I want to order 20 red roses.", {**CTX, "environment": "florist"})
    assert r.quantity == 20 and model.methods[0] == "json_schema"
    system, user = model.seen[0][0].content, model.seen[0][1].content
    assert "dental_cleaning" in system and "red_roses" in system        # catalogue codes are in the prompt
    assert "2026-12-11" in user and '"environment": "florist"' in user and "I want to order 20 red roses." in user


def test_llm_detector_accepts_dict_output():
    model = FakeChatModel({"intent": "book_appointment", "domain": "clinic", "service": "dental_cleaning"})
    assert LLMIntentDetector(model).detect("x", CTX).service == "dental_cleaning"


def test_llm_failure_falls_back_to_rules():
    det = LLMIntentDetector(FakeChatModel(fail=True), fallback=RuleBasedIntentDetector())
    r = det.detect("I want to order 20 red roses.", CTX)
    assert r.intent == "place_order" and r.quantity == 20


def test_llm_failure_without_fallback_raises():
    with pytest.raises(RuntimeError):
        LLMIntentDetector(FakeChatModel(fail=True)).detect("hi", CTX)


def test_agent_survives_a_broken_nlu_component():
    class Broken:
        def detect(self, text, context):
            raise RuntimeError("boom")

    r = BookingAgent(detector=Broken()).chat("hello", thread_id="x", environment="clinic")
    assert r.text and count("appointments") == 0


def test_agent_runs_on_scripted_llm_output():
    """The graph only needs IntentResult objects -- any detector (LLM or not) can drive it."""
    script = iter([
        IntentResult(intent="book_appointment", domain="clinic", service="dental_cleaning", date="2026-12-12", time_preference="morning"),
        IntentResult(intent="provide_information", domain="clinic", confirmation="yes"),
    ])

    class Scripted:
        def detect(self, text, context):
            return next(script)

    agent = BookingAgent(detector=Scripted())
    r = agent.chat("whatever", thread_id="s", environment="clinic", user_id="P001")
    assert r.stage == "awaiting_confirmation"
    assert agent.chat("whatever", thread_id="s", environment="clinic", user_id="P001").booking_status == "confirmed"


def test_provider_selection_offline_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    assert get_chat_model(get_settings()) is None
    assert isinstance(get_intent_detector(get_settings()), RuleBasedIntentDetector)


@pytest.mark.live
@pytest.mark.skipif(not os.getenv("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_claude_intent_detection(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    det = LLMIntentDetector(get_chat_model(get_settings()))
    r = det.detect("I want to order 20 red roses.", {**CTX, "environment": "unknown"})
    assert (r.intent, r.domain, r.quantity) == ("place_order", "florist", 20)
    r = det.detect("I want to book a dental cleaning appointment.", CTX)
    assert (r.intent, r.domain, r.service) == ("book_appointment", "clinic", "dental_cleaning")
