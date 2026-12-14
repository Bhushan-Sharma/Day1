import pytest

from booking_agent.core.guards import is_explicit_confirmation
from booking_agent.core.intent import IntentClassifier

clf = IntentClassifier()


@pytest.mark.parametrize(
    "text,intent,business",
    [
        ("I want to book an appointment.", "book", None),  # ambiguous across businesses
        ("I want to place an order", "book", None),
        ("Show me available doctors tomorrow.", "browse", "clinic"),
        ("Book an appointment with Dr. Smith.", "book", "clinic"),
        ("I want to book a class.", "book", "flourish"),
        ("Show me available classes this weekend.", "browse", "flourish"),
        ("Book two seats for the cooking class.", "book", "flourish"),
        ("What's the status of APT-1A2B3C4D?", "check_status", "clinic"),
        ("Never mind, cancel that", "cancel_flow", None),
        ("Yes", "confirm", None),
    ],
)
def test_intent_classification(text, intent, business):
    result = clf.classify(text)
    assert result.intent == intent
    assert result.business_hint == business


def test_ambiguous_booking_is_flagged():
    assert "ambiguous" in clf.classify("I'd like to make a booking").note


def test_cross_environment_note():
    result = clf.classify("book a yoga class", active_environment="clinic")
    assert result.business_hint == "flourish" and "active environment" in result.note


@pytest.mark.parametrize("text", ["yes", "Yes!", "yes please", "Confirm", "go ahead", "Sure, book it", "ok", "Yep that's right",
                                  "Yes, please confirm."])  # last one = mobile "Confirm booking" button
def test_explicit_confirmations(text):
    assert is_explicit_confirmation(text)


@pytest.mark.parametrize(
    "text",
    ["", "no", "yes but change to 2pm", "wait", "can you book it?", "not yet", "yes, actually make it 3 seats",
     "hmm", "Dr. Smith tomorrow", "I don't know",
     "Cancel this booking, please.", "I'd like to change the time"],  # mobile Cancel / Change buttons
)
def test_not_confirmations(text):
    assert not is_explicit_confirmation(text)
