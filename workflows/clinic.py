"""Clinic-specific logic: service normalisation, slot selection, alternatives, wording."""
from __future__ import annotations

from typing import Any

from database import db
from parsing import fmt_date, fmt_time, matches_time_pref
from playbook import SlotDef, Step, safe_format
from workflows.base import BaseWorkflow, Work

MAX_ALTERNATIVES = 4


def _minutes(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _pref_text(pref: str | None) -> str:
    if not pref or pref == "any":
        return ""
    if pref in ("morning", "afternoon", "evening"):
        return f" in the {pref}"
    return f" at {fmt_time(pref)}"


class ClinicWorkflow(BaseWorkflow):
    domain = "clinic"
    node_name = "clinic_booking"
    identity_slots = ("patient_name", "patient_phone")
    identity_key = "patient"
    record_key = "appointment"
    profile_tool = "get_patient_details"
    profile_arg = "patient_id"
    conflict_invalidates = ("available_slots", "selected_slot")

    def make_handlers(self):
        return {"choose_slot": self.choose_slot}

    # ---- slot validation against the service catalogue
    def normalize_slot(self, name: str, sd: SlotDef, value: Any):
        if sd.validator != "service":
            return super().normalize_slot(name, sd, value)
        text = str(value).strip().lower()
        code = text.replace(" ", "_").replace("-", "_")
        services = db.list_services()
        for s in services:
            if code == s["code"]:
                return s["code"], None
        for s in services:
            names = [s["name"].lower(), *s["aliases"]]
            if any(text == n or n in text or text in n for n in names if len(text) >= 4 or text == n):
                return s["code"], None
        offered = ", ".join(s["name"].lower() for s in services)
        return None, f"Sorry, we don't offer \"{value}\". We offer: {offered}."

    # ---- selecting the slot to propose
    def choose_slot(self, w: Work, step: Step) -> bool:
        all_slots: list[dict] = w.results.get("available_slots") or []
        date, pref = w.slots["date"], w.slots.get("time_preference", "any")
        doctor = (w.slots.get("doctor_name") or "").lower()
        cand = [s for s in all_slots if not doctor or doctor in s["doctor_name"].lower()]
        if doctor and not cand and all_slots:
            w.notes.append(f"{w.slots['doctor_name']} has no availability for this service in the next two weeks, so I'm looking at all doctors.")
            w.slots.pop("doctor_name", None)
            cand = all_slots
        day = [s for s in cand if s["date"] == date]
        matches = sorted((s for s in day if matches_time_pref(s["time"], pref)), key=lambda s: (s["time"], s["doctor_id"]))
        if matches:
            w.results["selected_slot"] = matches[0]
            seen = {matches[0]["time"]}
            w.results["other_options"] = [s for s in matches[1:] if not (s["time"] in seen or seen.add(s["time"]))][:3]
            return False
        alternatives = self._alternatives(cand, date, pref)
        requested = f"{fmt_date(date)}{_pref_text(pref)}"
        if alternatives:
            w.respond("alternatives", requested=requested, options=self._lines(alternatives), same_day=bool(day))
        else:
            w.respond("alternatives_none", requested=requested)
        return True

    @staticmethod
    def _alternatives(cand: list[dict], date: str, pref: str | None) -> list[dict]:
        day = [s for s in cand if s["date"] == date]
        if day:
            if pref and ":" in pref:
                pool = sorted(day, key=lambda s: (abs(_minutes(s["time"]) - _minutes(pref)), s["time"]))
            else:
                pool = sorted(day, key=lambda s: s["time"])
        else:
            pool = sorted((s for s in cand if s["date"] > date), key=lambda s: (s["date"], s["time"]))
        out, seen = [], set()
        for s in pool:
            key = (s["date"], s["time"])
            if key not in seen:
                seen.add(key)
                out.append(s)
            if len(out) == MAX_ALTERNATIVES:
                break
        return sorted(out, key=lambda s: (s["date"], s["time"]))

    @staticmethod
    def _lines(slots: list[dict]) -> str:
        return "\n".join(f"- {fmt_date(s['date'])} at {fmt_time(s['time'])} with {s['doctor_name']}" for s in slots)

    # ---- confirmation wording
    def describe_pending(self, w: Work) -> str:
        s, p = w.results["selected_slot"], w.results.get("patient") or {}
        return (
            f"- Service: {self._service_name(w.slots['service'])}\n"
            f"- Doctor: {s['doctor_name']}\n"
            f"- When: {fmt_date(s['date'])} at {fmt_time(s['time'])}\n"
            f"- Patient: {p.get('name', w.slots.get('patient_name', ''))}"
        )

    def other_text(self, w: Work) -> str:
        others = w.results.get("other_options") or []
        if not others:
            return ""
        times = ", ".join(fmt_time(s["time"]) for s in others)
        return f"\n(Other matching times that day: {times}.)\n"

    @staticmethod
    def _service_name(code: str) -> str:
        return code.replace("_", " ").title()

    # ---- rendering
    def render(self, kind: str, data: dict, state: dict) -> str:
        if kind == "success":
            b = data.get("booking") or {}
            data = {**data, **b, "when": f"{fmt_date(b['date'])} at {fmt_time(b['time'])}" if b else ""}
        return super().render(kind, data, state)
