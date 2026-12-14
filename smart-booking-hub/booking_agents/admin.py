"""Owner dashboard: view, filter and update bookings and orders across every business.

Served at /admin (page) and /admin/api/... (JSON). Uses the same auth as /setup:
Authorization: Bearer ADMIN_TOKEN, or open when DEMO_MODE=1 and no ADMIN_TOKEN is set.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

# Which status changes the owner may make, per record kind.
STATUSES = {
    "appointment": ["confirmed", "completed", "no_show", "cancelled"],
    "order": ["confirmed", "out_for_delivery", "delivered", "cancelled"],
}
# Statuses that count towards revenue.
EARNING = {"confirmed", "completed", "out_for_delivery", "delivered"}


def amount(rec: dict) -> float:
    """Money value of one record: order total, or the appointment's price."""
    d = rec["data"]
    value = d.get("total") if rec["kind"] == "order" else d.get("price")
    return float(value or 0)


def summarize(records: list[dict], timezone: str) -> dict:
    """Headline numbers for one business's dashboard cards."""
    today = datetime.now(ZoneInfo(timezone)).date().isoformat()
    by_status = Counter(r["status"] for r in records)
    return {
        "total": len(records),
        "by_status": dict(by_status),
        "today": sum(1 for r in records if r["data"].get("date") == today and r["status"] != "cancelled"),
        "upcoming": sum(1 for r in records if r["data"].get("date", "") >= today and r["status"] == "confirmed"),
        "revenue": round(sum(amount(r) for r in records if r["status"] in EARNING), 2),
        "cancel_rate": round(by_status.get("cancelled", 0) / len(records), 3) if records else 0.0,
    }


def matches(rec: dict, q: str | None, date: str | None) -> bool:
    """Free-text search over id, phone, customer name and notes, plus an exact date filter."""
    d = rec["data"]
    if date and d.get("date") != date:
        return False
    if q:
        hay = " ".join(str(x) for x in (rec["id"], rec["phone"], d.get("customer_name", ""),
                                         d.get("resource_name", ""), d.get("notes", ""))).lower()
        return q.lower().strip() in hay
    return True


def allowed_statuses(kind: str) -> list[str]:
    return STATUSES.get(kind, [])
