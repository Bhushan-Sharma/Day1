"""Florist scenarios (required tests 2, 5, 6 for orders + stock/price handling)."""
from __future__ import annotations

import graph
from tests.conftest import Chat, count, rows, stock
from tools.base import fail, faults


def order_until_confirmation(chat: Chat, qty: int = 20):
    chat.say(f"I want to order {qty} red roses.")
    chat.say("12 Rose Street, Springfield")
    return chat.say("tomorrow")


# ---------------------------------------------------------------- TEST 2
def test_2_order_20_red_roses_end_to_end(florist):
    r = florist.say("I want to order 20 red roses.")
    assert "delivery address" in r.text and "name" not in r.text.lower()   # customer known from app context
    r = florist.say("12 Rose Street, Springfield")
    assert "date" in r.text.lower()
    r = florist.say("tomorrow")
    assert r.stage == "awaiting_confirmation"
    assert "$75.00" in r.text and "Red Roses × 20" in r.text               # 20 x $3.50 + $5 delivery
    assert count("orders") == 0 and stock("red_roses") == 200               # nothing happens before "yes"

    r = florist.say("yes")
    assert r.booking_status == "confirmed" and r.stage == "completed"
    assert r.booking["order_id"] in r.text and r.booking["total"] == 75.0
    o = rows("SELECT * FROM orders")
    assert len(o) == 1 and o[0]["status"] == "confirmed" and o[0]["quantity"] == 20 and o[0]["total_cents"] == 7500
    assert stock("red_roses") == 180


def test_free_delivery_over_100(florist):
    r = order_until_confirmation(florist, qty=40)
    assert "$140.00" in r.text and "Delivery fee: $0.00" in r.text


def test_anonymous_customer_is_registered(agent):
    chat = Chat(agent, "florist")
    chat.say("order 5 sunflowers")
    chat.say("I'm Frank Miller and my number is 555 777 8888")
    chat.say("9 Park Lane, Springfield")
    r = chat.say("Dec 20")
    assert r.stage == "awaiting_confirmation" and "Frank Miller" in r.text
    assert chat.say("yes").booking_status == "confirmed"
    assert count("customers", "name = 'Frank Miller'") == 1


def test_insufficient_stock_offers_alternative_quantity(florist):
    r = florist.say("I want to order 250 red roses")
    assert "only have 200" in r.text and count("orders") == 0
    r = florist.say("150")
    assert "delivery address" in r.text            # resumed the flow with the new quantity


def test_ambiguous_product_asks_which_one(florist):
    r = florist.say("I'd like to order 10 roses")
    assert "Red Roses" in r.text and "White Roses" in r.text and "Which one" in r.text
    r = florist.say("red roses")
    assert "delivery address" in r.text


def test_unknown_product_is_reported(florist):
    florist.say("I want to order some flowers")
    r = florist.say("unicorn")
    assert "couldn't find" in r.text and count("orders") == 0


def test_browsing_catalogue_creates_nothing(florist):
    r = florist.say("what flowers do you have?")
    assert "Red Roses" in r.text and "Orchids" in r.text
    assert count("orders") == 0 and r.stage != "awaiting_confirmation"
    r = florist.say("20 red roses")                # can continue straight into an order afterwards
    assert "delivery address" in r.text


def test_changing_quantity_at_confirmation_reprices(florist):
    order_until_confirmation(florist)
    r = florist.say("make it 10 instead")
    assert "$40.00" in r.text and r.stage == "awaiting_confirmation"        # 10 x 3.50 + 5
    r = florist.say("yes")
    assert rows("SELECT quantity, total_cents FROM orders")[0] == {"quantity": 10, "total_cents": 4000}
    assert stock("red_roses") == 190


# ---------------------------------------------------------------- TEST 5
def test_5_transient_error_retried_exactly_one_order(florist):
    order_until_confirmation(florist)
    faults.fail_next("place_order", times=1)
    r = florist.say("yes")
    assert r.booking_status == "confirmed" and faults.calls["place_order"] == 2
    assert count("orders") == 1 and stock("red_roses") == 180


def test_5_failure_after_commit_no_duplicate_order_or_double_stock_deduction(florist):
    order_until_confirmation(florist)
    faults.fail_next("place_order", times=1, phase="after_commit")
    r = florist.say("yes")
    assert r.booking_status == "confirmed"
    assert count("orders") == 1 and stock("red_roses") == 180


def test_5_retries_exhausted_no_order_stock_untouched(florist):
    order_until_confirmation(florist)
    faults.fail_next("place_order", times=10)
    r = florist.say("yes")
    assert faults.calls["place_order"] == 3 and r.booking_status == "failed"
    assert "nothing was ordered" in r.text and "✅" not in r.text
    assert count("orders") == 0 and stock("red_roses") == 200


def test_price_change_between_confirmation_and_order_is_surfaced(florist):
    from database import db
    order_until_confirmation(florist)
    with db.connection() as conn:
        conn.execute("UPDATE products SET price_cents = 400 WHERE code = 'red_roses'")
    r = florist.say("yes")
    assert count("orders") == 0 and "price changed" in r.text
    assert r.stage == "awaiting_confirmation" and "$85.00" in r.text         # re-confirm at the new price


def test_unverifiable_order_is_not_reported_as_success(florist, monkeypatch):
    order_until_confirmation(florist)
    real = graph.run_tool
    monkeypatch.setattr(graph, "run_tool", lambda d, n, a: fail("validation_failed", "x", problems=["total does not match"], order_id="ORD-X")
                        if n == "validate_order" else real(d, n, a))
    r = florist.say("yes")
    assert r.booking_status == "failed" and "✅" not in r.text and "could not verify" in r.text


# ---------------------------------------------------------------- TEST 6
def test_6_changes_mind_before_confirmation(florist):
    order_until_confirmation(florist)
    r = florist.say("actually, cancel that")
    assert r.booking_status == "cancelled" and "Nothing was ordered" in r.text
    assert count("orders") == 0 and stock("red_roses") == 200
    florist.say("yes")
    assert count("orders") == 0


def test_declining_with_no_cancels(florist):
    order_until_confirmation(florist)
    assert florist.say("no").booking_status == "cancelled"
    assert count("orders") == 0


import pytest


@pytest.mark.parametrize("msg", ["hmm let me think about it", "how long will delivery take?", "maybe"])
def test_only_an_explicit_yes_places_the_order(florist, msg):
    order_until_confirmation(florist)
    r = florist.say(msg)
    assert count("orders") == 0 and stock("red_roses") == 200
    assert r.stage == "awaiting_confirmation"
