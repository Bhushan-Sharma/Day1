"""Owner dashboard: summary numbers, filters, status changes and auth."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from booking_agents import admin
from tests.test_server import app  # noqa: F401  (reuse the fake-model app fixture)

AUTH = {"Authorization": "Bearer admintok"}


def _rec(kind, status, date, amount, **extra):
    key = "total" if kind == "order" else "price"
    return {"id": "X", "kind": kind, "status": status, "phone": "9876543210",
            "data": {"date": date, key: amount, **extra}}


def test_summarize_counts_and_revenue():
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    recs = [_rec("appointment", "confirmed", today, 500),
            _rec("appointment", "completed", "2020-01-01", 300),
            _rec("appointment", "cancelled", today, 500),
            _rec("appointment", "confirmed", "2099-01-01", 200)]
    s = admin.summarize(recs, "Asia/Kolkata")
    assert s["total"] == 4
    assert s["today"] == 1                 # cancelled one does not count
    assert s["upcoming"] == 2              # today + 2099, confirmed only
    assert s["revenue"] == 1000            # 500 + 300 + 200, cancelled excluded
    assert s["cancel_rate"] == 0.25
    assert admin.summarize([], "Asia/Kolkata")["cancel_rate"] == 0.0


def test_matches_search_and_date():
    r = _rec("appointment", "confirmed", "2026-12-20", 500, customer_name="Ankit Kumar", notes="fever")
    assert admin.matches(r, "ankit", None)
    assert admin.matches(r, "FEVER", "2026-12-20")
    assert admin.matches(r, "98765", None)
    assert not admin.matches(r, "rahul", None)
    assert not admin.matches(r, None, "2026-12-21")


@pytest.fixture
def seeded(app):  # noqa: F811
    store = app.agents()["clinic"].store
    a = store.create_record("clinic", "appointment", "9876543210",
                            {"date": "2099-01-05", "time": "10:00", "customer_name": "Ankit Kumar",
                             "resource_name": "Dr. A. Sharma", "price": 500}, slot_key="dr-sharma|2099-01-05|10:00")
    b = store.create_record("clinic", "appointment", "9123456780",
                            {"date": "2099-01-06", "time": "11:00", "customer_name": "Riya",
                             "resource_name": "Dr. A. Sharma", "price": 500}, slot_key="dr-sharma|2099-01-06|11:00")
    return app, a, b


def test_dashboard_requires_token(seeded):
    app, *_ = seeded
    c = TestClient(app.app)
    assert c.get("/admin").status_code == 200   # the page itself is public; its data is not
    assert c.get("/admin/api/overview").status_code == 401
    assert c.get("/admin/api/overview", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_overview_and_filters(seeded):
    app, a, b = seeded
    c = TestClient(app.app)
    ov = c.get("/admin/api/overview", headers=AUTH).json()
    clinic = next(x for x in ov["businesses"] if x["key"] == "clinic")
    assert clinic["summary"]["total"] == 2 and clinic["summary"]["revenue"] == 1000
    assert "no_show" in ov["statuses"]["appointment"]
    got = c.get("/admin/api/clinic/records", params={"q": "ankit"}, headers=AUTH).json()
    assert [r["id"] for r in got["records"]] == [a["id"]]
    got = c.get("/admin/api/clinic/records", params={"date": "2099-01-06"}, headers=AUTH).json()
    assert [r["id"] for r in got["records"]] == [b["id"]]


def test_status_change_rules(seeded):
    app, a, _ = seeded
    c = TestClient(app.app)
    url = f"/admin/api/clinic/records/{a['id']}"
    assert c.patch(url, json={"status": "completed"}, headers=AUTH).json()["status"] == "completed"
    assert c.patch(url, json={"status": "delivered"}, headers=AUTH).status_code == 422   # order-only status
    assert c.patch("/admin/api/clinic/records/APT-NOPE", json={"status": "cancelled"}, headers=AUTH).status_code == 404


def test_reconfirm_conflict_returns_409(seeded):
    app, a, _ = seeded
    store = app.agents()["clinic"].store
    c = TestClient(app.app)
    c.patch(f"/admin/api/clinic/records/{a['id']}", json={"status": "cancelled"}, headers=AUTH)
    store.create_record("clinic", "appointment", "9000000000", {"date": "2099-01-05"},
                        slot_key="dr-sharma|2099-01-05|10:00")   # someone else takes the freed slot
    r = c.patch(f"/admin/api/clinic/records/{a['id']}", json={"status": "confirmed"}, headers=AUTH)
    assert r.status_code == 409
