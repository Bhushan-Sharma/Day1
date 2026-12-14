"""Offline walkthrough of both booking workflows - no API key needed.

    python -m booking_agent.app.demo

The LLM's *decisions* are scripted (ScriptedLLM), but everything else is real:
tool execution, validation, confirmation guards, runtime isolation and the
mock backends. Each scripted step reads the actual tool results, so the slots,
prices and booking ids printed come from the backend.
For a live LLM, use the CLI or web UI instead.
"""
from __future__ import annotations

import asyncio
import json

from ..config import Settings
from ..factory import build_container
from ..llm.scripted import ScriptedLLM, call, last_tool_result, say

DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"


def _fmt_slots(m):
    slots = last_tool_result(m, "get_clinic_availability")["data"]["slots"][:4]
    return "Dr. Smith has these slots:\n" + "\n".join(f"  - {s['start'][11:]}" for s in slots) + "\nWhich time would you prefer?"


def _summary(m, tool):
    summary = last_tool_result(m, tool)["data"]["summary"]
    return "Here is your booking summary:\n" + "\n".join(f"  {k}: {v}" for k, v in summary.items()) + "\nShall I confirm it?"


def clinic_script(llm: ScriptedLLM, date: str):
    pending = lambda m: last_tool_result(m, "prepare_clinic_appointment")["data"]["pending_booking_id"]
    slot = lambda m: last_tool_result(m, "get_clinic_availability")["data"]["slots"][1]["start"]
    return [
        ("I want to book an appointment.", [
            say("Are you looking to book a clinic appointment or a Flourish class?")]),
        ("Clinic appointment.", [
            call("select_business_context", business="clinic"),
            say("Which doctor or appointment type are you looking for?")]),
        ("Dr. Smith, a general consultation.", [
            call("get_clinic_providers", name_query="Smith"),
            say("What date would you prefer?")]),
        (f"{date} please.", [
            call("get_clinic_availability", appointment_type_id="general_consultation", date=date, provider_id="prov_smith"),
            lambda s, m, t: say(_fmt_slots(m))]),
        ("The second one.", [say("Please provide the patient's full name, date of birth and phone number.")]),
        ("Sam Rivera, 4 March 1990, 555-201-3344.", [
            lambda s, m, t: call("prepare_clinic_appointment", provider_id="prov_smith",
                                 appointment_type_id="general_consultation", start=slot(m),
                                 new_patient={"full_name": "Sam Rivera", "date_of_birth": "1990-03-04", "phone": "555-201-3344"}),
            lambda s, m, t: say(_summary(m, "prepare_clinic_appointment"))]),
        ("Yes.", [
            lambda s, m, t: call("create_clinic_appointment", pending_booking_id=pending(m)),
            lambda s, m, t: say("Your appointment has been booked successfully. Confirmation id: "
                                + last_tool_result(m)["data"]["id"])]),
    ]


def flourish_script(llm: ScriptedLLM, date_from: str, date_to: str):
    sessions = lambda m: last_tool_result(m, "get_class_availability")["data"]["sessions"]
    pending = lambda m: last_tool_result(m, "prepare_flourish_booking")["data"]["pending_booking_id"]
    return [
        ("Book two seats for the cooking class.", [
            call("get_available_classes", name_query="cooking"),
            say("We have two cooking classes: Italian Cooking Basics ($65/seat) and Sourdough Bread Workshop ($80/seat). Which one?")]),
        ("Italian, sometime in the next week.", [
            call("get_class_availability", date=date_from, date_to=date_to, class_id="cls_italian", min_seats=2),
            lambda s, m, t: say("Sessions with at least 2 seats:\n" + "\n".join(
                f"  - {x['start'].replace('T', ' ')} ({x['seats_left']} left)" for x in sessions(m)[:4]))]),
        ("The first one. Email alex.morgan@example.com, we're both adults.", [
            call("get_customer_details", email="alex.morgan@example.com"),
            lambda s, m, t: call("prepare_flourish_booking", session_id=sessions(m)[0]["session_id"], seats=2,
                                 customer_id="cus_2001", participants_meet_min_age=True),
            lambda s, m, t: say(_summary(m, "prepare_flourish_booking"))]),
        ("Yes", [
            lambda s, m, t: call("create_flourish_booking", pending_booking_id=pending(m)),
            lambda s, m, t: say("Booked! Booking id {id}, total {total_price} {currency}.".format(**last_tool_result(m)["data"]))]),
    ]


async def run_script(container, llm, env, script):
    session = container.sessions.create(env)
    print(f"\n{BOLD}=== environment_type={env} ==={RESET}")
    for user_text, steps in script:
        llm.add(*steps)
        reply = await container.agent.handle_message(session, user_text)
        print(f"{BOLD}User:{RESET} {user_text}")
        for c in reply.tool_calls:
            print(f"{DIM}  [tool] {c['name']} {json.dumps(c['arguments'])} -> {'ok' if c['ok'] else c['result']['error']['code']}{RESET}")
        print(f"{BOLD}Agent:{RESET} {reply.text}\n")


async def main() -> None:
    from datetime import timedelta

    llm = ScriptedLLM()
    container = build_container(Settings(llm_provider="scripted"), llm=llm)
    today = container.clock.now().date()
    weekday = today + timedelta(days=1)
    while weekday.weekday() > 4:  # Dr. Smith works Mon-Fri
        weekday += timedelta(days=1)
    try:
        await run_script(container, llm, "auto", clinic_script(llm, weekday.isoformat()))
        await run_script(container, llm, "flourish",
                         flourish_script(llm, (today + timedelta(days=1)).isoformat(), (today + timedelta(days=8)).isoformat()))
    finally:
        await container.aclose()


if __name__ == "__main__":
    asyncio.run(main())
