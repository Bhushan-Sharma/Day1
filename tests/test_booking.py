from datetime import date, timedelta
from types import SimpleNamespace

from booking_agent.guardrails import ApprovalHook
from booking_agent.store import BookingStore
from booking_agent.tools import make_tools

TOMORROW = (date.today() + timedelta(days=1)).isoformat()


def tools_for(customer, store):
    return {t.tool_name: t for t in make_tools(store, customer)}


def test_search_filters_by_party_and_cuisine():
    store = BookingStore()
    res = store.search(TOMORROW, 4, cuisine="italian")
    assert res and all(r["table_seats"] >= 4 and r["cuisine"] == "italian" for r in res)


def test_hold_then_book_then_slot_is_gone():
    store = BookingStore()
    slot = store.search(TOMORROW, 2)[0]
    hold = store.hold(slot["slot_id"], "alice")
    assert hold["ok"]
    assert not store.hold(slot["slot_id"], "bob")["ok"]  # held by alice
    b = store.confirm(hold["hold_id"], "alice", "Alice", 2)
    assert b["ok"]
    assert slot["slot_id"] not in [r["slot_id"] for r in store.search(TOMORROW, 2)]


def test_confirm_is_idempotent():
    store = BookingStore()
    slot = store.search(TOMORROW, 2)[0]
    h = store.hold(slot["slot_id"], "alice")["hold_id"]
    first = store.confirm(h, "alice", "Alice", 2)
    again = store.confirm(h, "alice", "Alice", 2)
    assert first["booking_id"] == again["booking_id"]
    assert len(store.list_bookings("alice")) == 1


def test_cannot_cancel_someone_elses_booking():
    store = BookingStore()
    slot = store.search(TOMORROW, 2)[0]
    h = store.hold(slot["slot_id"], "alice")["hold_id"]
    bid = store.confirm(h, "alice", "Alice", 2)["booking_id"]
    assert not store.cancel(bid, "mallory")["ok"]
    assert store.cancel(bid, "alice")["ok"]
    assert store.list_bookings("alice") == []


def test_cannot_confirm_someone_elses_hold():
    store = BookingStore()
    slot = store.search(TOMORROW, 2)[0]
    h = store.hold(slot["slot_id"], "alice")["hold_id"]
    assert not store.confirm(h, "mallory", "M", 2)["ok"]


def test_tools_are_scoped_to_customer():
    store = BookingStore()
    t = tools_for("alice", store)
    slot = t["search_availability"](TOMORROW, 2)[0]
    hold = t["hold_slot"](slot["slot_id"])
    t["create_booking"](hold["hold_id"], "Alice", 2)
    assert len(t["list_my_bookings"]()) == 1
    assert tools_for("bob", store)["list_my_bookings"]() == []


def _event(name):
    return SimpleNamespace(tool_use={"name": name, "input": {}}, cancel_tool=False)


def test_approval_hook_blocks_sensitive_tools_when_denied():
    hook = ApprovalHook(lambda n, a: False)
    ev = _event("create_booking")
    hook.check(ev)
    assert ev.cancel_tool


def test_approval_hook_allows_when_approved_and_ignores_safe_tools():
    ev = _event("create_booking")
    ApprovalHook(lambda n, a: True).check(ev)
    assert not ev.cancel_tool
    ev2 = _event("search_availability")
    ApprovalHook(lambda n, a: False).check(ev2)  # never asked for read-only tools
    assert not ev2.cancel_tool
