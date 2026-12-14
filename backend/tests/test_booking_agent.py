"""Automated tests for CityCare Clinic & Petal & Stem Florist booking agent."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import app as flask_app_module  # noqa: E402
import database as db  # noqa: E402


def _next_weekday_iso(working_days: list[str], start_offset: int = 1) -> str:
    cur = date.today() + timedelta(days=start_offset)
    for _ in range(14):
        if cur.strftime("%a") in working_days:
            return cur.isoformat()
        cur += timedelta(days=1)
    return cur.isoformat()


class BookingAgentTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        os.environ["BOOKING_DB_PATH"] = self.tmp.name
        db.init_db()
        self.client = flask_app_module.create_app().test_client()

    def tearDown(self):
        os.environ.pop("BOOKING_DB_PATH", None)
        if os.path.exists(self.tmp.name):
            os.unlink(self.tmp.name)

    def test_one_shot_clinic_booking_and_conflict_prevention(self):
        doc = db.get_doctor("dr-priya")
        target_date = _next_weekday_iso(doc["working_days"])

        resp = self.client.post(
            "/api/chat",
            json={
                "session_id": "test-s1",
                "business_id": "clinic",
                "message": f"Book an appointment with Dr. Priya Sharma on {target_date} at 10:00am for Riya Patel, phone 555-0199",
            },
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        card = payload["message"]["metadata"]["booking_card"]
        self.assertIsNotNone(card)
        self.assertEqual(card["type"], "appointment")
        code = card["data"]["booking_code"]
        self.assertTrue(code.startswith("CC-"))
        self.assertEqual(card["data"]["patient_name"], "Riya Patel")

        # Attempt double booking same doctor, date, slot
        resp2 = self.client.post(
            "/api/chat",
            json={
                "session_id": "test-s2",
                "business_id": "clinic",
                "message": f"Book Dr. Priya on {target_date} at 10:00am for Sam Roy, 555-3333",
            },
        )
        self.assertEqual(resp2.status_code, 200)
        p2 = resp2.get_json()
        self.assertIsNone(p2["message"]["metadata"]["booking_card"])
        self.assertIn("isn't available", p2["message"]["content"])
        self.assertNotIn("10:00", p2["message"]["metadata"]["available_slots"])

    def test_multi_turn_clinic_booking_reschedule_and_cancel(self):
        doc = db.get_doctor("dr-elena")
        target_date = _next_weekday_iso(doc["working_days"], start_offset=1)

        r1 = self.client.post(
            "/api/chat",
            json={"session_id": "multi-1", "business_id": "clinic", "message": "I have a skin rash"},
        ).get_json()
        self.assertIn("Dr. Elena Vance", r1["message"]["content"])

        r2 = self.client.post(
            "/api/chat",
            json={"session_id": "multi-1", "business_id": "clinic", "message": target_date},
        ).get_json()
        self.assertTrue(len(r2["message"]["metadata"]["available_slots"]) > 0)
        chosen_slot = r2["message"]["metadata"]["available_slots"][0]

        self.client.post(
            "/api/chat",
            json={"session_id": "multi-1", "business_id": "clinic", "message": chosen_slot},
        )

        r4 = self.client.post(
            "/api/chat",
            json={"session_id": "multi-1", "business_id": "clinic", "message": "Neha Kapoor, 555-4411"},
        ).get_json()
        card = r4["message"]["metadata"]["booking_card"]
        self.assertIsNotNone(card)
        code = card["data"]["booking_code"]

        # Reschedule
        new_slot = r2["message"]["metadata"]["available_slots"][1]
        r5 = self.client.post(
            "/api/chat",
            json={
                "session_id": "multi-1",
                "business_id": "clinic",
                "message": f"Reschedule {code} to {target_date} at {new_slot}",
            },
        ).get_json()
        self.assertEqual(r5["message"]["metadata"]["booking_card"]["data"]["time_slot"], new_slot)

        # Cancel
        r6 = self.client.post(
            "/api/chat",
            json={"session_id": "multi-1", "business_id": "clinic", "message": f"Cancel {code}"},
        ).get_json()
        self.assertEqual(r6["message"]["metadata"]["booking_card"]["data"]["status"], "cancelled")

    def test_florist_order_booking(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        resp = self.client.post(
            "/api/chat",
            json={
                "session_id": "florist-1",
                "business_id": "florist",
                "message": f"Order Crimson Romance Bouquet for {tomorrow} morning, deliver to Sarah at 123 Oak St, from Mike, 555-7788",
            },
        )
        self.assertEqual(resp.status_code, 200)
        card = resp.get_json()["message"]["metadata"]["booking_card"]
        self.assertIsNotNone(card)
        self.assertEqual(card["type"], "flower_order")
        self.assertEqual(card["data"]["recipient_name"], "Sarah")
        self.assertEqual(card["data"]["customer_name"], "Mike")
        self.assertTrue(card["data"]["booking_code"].startswith("PS-"))


if __name__ == "__main__":
    unittest.main()
