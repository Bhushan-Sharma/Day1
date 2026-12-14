"""SQLite-backed booking store (free, zero setup). Swap for a real API later."""
from __future__ import annotations

import sqlite3
import uuid
from datetime import date, datetime, timedelta, timezone

RESTAURANTS = {
    "r1": {"name": "Spice Route", "cuisine": "indian",
           "policy": "Free cancellation up to 2h before. Tables held 15 min after start."},
    "r2": {"name": "Trattoria Roma", "cuisine": "italian",
           "policy": "Free cancellation up to 24h before; late cancellations may incur a fee."},
    "r3": {"name": "Sakura Garden", "cuisine": "japanese",
           "policy": "Free cancellation up to 4h before. Parties of 6+ need a phone call to confirm."},
}
TIMES = ["18:00", "19:00", "20:00", "21:00"]
SEATS = [2, 2, 4, 4, 6]
HOLD_MINUTES = 10


def _now() -> datetime:
    return datetime.now(timezone.utc)


class BookingStore:
    def __init__(self, path: str = ":memory:", seed: bool = True):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS slots(
              id TEXT PRIMARY KEY, restaurant_id TEXT, day TEXT, time TEXT, seats INTEGER);
            CREATE TABLE IF NOT EXISTS holds(
              id TEXT PRIMARY KEY, slot_id TEXT, customer_id TEXT, expires_at TEXT);
            CREATE TABLE IF NOT EXISTS bookings(
              id TEXT PRIMARY KEY, slot_id TEXT UNIQUE, hold_id TEXT UNIQUE,
              customer_id TEXT, customer_name TEXT, party_size INTEGER, status TEXT);
            """
        )
        if seed and not self.db.execute("SELECT 1 FROM slots LIMIT 1").fetchone():
            self._seed()

    def _seed(self, days: int = 14) -> None:
        today = date.today()
        n = 0
        for d in range(days):
            day = (today + timedelta(days=d)).isoformat()
            for rid in RESTAURANTS:
                for t in TIMES:
                    for seats in SEATS:
                        n += 1
                        self.db.execute(
                            "INSERT INTO slots VALUES (?,?,?,?,?)",
                            (f"s{n}", rid, day, t, seats),
                        )
        self.db.commit()

    # --- queries -----------------------------------------------------------
    def _free_clause(self) -> str:
        return (
            "id NOT IN (SELECT slot_id FROM bookings WHERE status='confirmed') "
            "AND id NOT IN (SELECT slot_id FROM holds WHERE expires_at > :now)"
        )

    def search(self, day: str, party_size: int, cuisine: str = "",
               time_from: str = "00:00", time_to: str = "23:59", limit: int = 8) -> list[dict]:
        rows = self.db.execute(
            f"SELECT * FROM slots WHERE day=:day AND seats>=:p AND time>=:tf AND time<=:tt "
            f"AND {self._free_clause()} ORDER BY time, seats LIMIT 200",
            {"day": day, "p": party_size, "tf": time_from, "tt": time_to, "now": _now().isoformat()},
        ).fetchall()
        out, seen = [], set()
        for r in rows:
            meta = RESTAURANTS[r["restaurant_id"]]
            if cuisine and cuisine.lower() not in meta["cuisine"]:
                continue
            key = (r["restaurant_id"], r["time"])  # one best-fit table per restaurant/time
            if key in seen:
                continue
            seen.add(key)
            out.append({"slot_id": r["id"], "restaurant_id": r["restaurant_id"],
                        "restaurant": meta["name"], "cuisine": meta["cuisine"],
                        "date": r["day"], "time": r["time"], "table_seats": r["seats"]})
            if len(out) >= limit:
                break
        return out

    def hold(self, slot_id: str, customer_id: str) -> dict:
        slot = self.db.execute(
            f"SELECT * FROM slots WHERE id=:id AND {self._free_clause()}",
            {"id": slot_id, "now": _now().isoformat()},
        ).fetchone()
        if not slot:
            return {"ok": False, "error": "Slot is no longer available. Search again."}
        hold_id = "h_" + uuid.uuid4().hex[:8]
        exp = (_now() + timedelta(minutes=HOLD_MINUTES)).isoformat()
        self.db.execute("INSERT INTO holds VALUES (?,?,?,?)", (hold_id, slot_id, customer_id, exp))
        self.db.commit()
        return {"ok": True, "hold_id": hold_id, "expires_at": exp, "slot_id": slot_id}

    def confirm(self, hold_id: str, customer_id: str, name: str, party_size: int) -> dict:
        existing = self.db.execute("SELECT * FROM bookings WHERE hold_id=?", (hold_id,)).fetchone()
        if existing:  # idempotent: retries never double-book
            return {"ok": True, "booking_id": existing["id"], "note": "already confirmed"}
        h = self.db.execute("SELECT * FROM holds WHERE id=?", (hold_id,)).fetchone()
        if not h or h["customer_id"] != customer_id:
            return {"ok": False, "error": "Unknown hold."}
        if h["expires_at"] <= _now().isoformat():
            return {"ok": False, "error": "Hold expired. Search and hold again."}
        bid = "b_" + uuid.uuid4().hex[:8]
        try:
            self.db.execute("INSERT INTO bookings VALUES (?,?,?,?,?,?,?)",
                            (bid, h["slot_id"], hold_id, customer_id, name, party_size, "confirmed"))
            self.db.commit()
        except sqlite3.IntegrityError:
            return {"ok": False, "error": "Slot was just taken."}
        return {"ok": True, "booking_id": bid, "slot_id": h["slot_id"]}

    def list_bookings(self, customer_id: str) -> list[dict]:
        rows = self.db.execute(
            "SELECT b.id, b.party_size, b.status, s.day, s.time, s.restaurant_id FROM bookings b "
            "JOIN slots s ON s.id=b.slot_id WHERE b.customer_id=? AND b.status='confirmed' "
            "ORDER BY s.day, s.time", (customer_id,)).fetchall()
        return [{"booking_id": r["id"], "restaurant": RESTAURANTS[r["restaurant_id"]]["name"],
                 "date": r["day"], "time": r["time"], "party_size": r["party_size"]} for r in rows]

    def cancel(self, booking_id: str, customer_id: str) -> dict:
        b = self.db.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
        if not b or b["customer_id"] != customer_id:  # authorization lives here, not in the prompt
            return {"ok": False, "error": "Booking not found for this customer."}
        self.db.execute("DELETE FROM bookings WHERE id=?", (booking_id,))  # frees the slot
        self.db.commit()
        return {"ok": True, "cancelled": booking_id}
