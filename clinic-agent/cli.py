"""
Run the clinic agent.

    python cli.py              # chat with the agent (needs GEMINI_API_KEY)
    python cli.py --web        # launch interactive web UI on http://127.0.0.1:8000
    python cli.py --seed       # rebuild the demo clinic database
    python cli.py --selftest   # exercise the booking tools without an API key
    python cli.py --audit      # show the audit trail
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import clinic_backend as clinic
import guardrails
import tools as toolmod
from guardrails import Guard, Policy, mask_phone

GREY, BOLD, RESET = "\033[90m", "\033[1m", "\033[0m"


def confirm(tool_name: str, args: dict[str, Any]) -> bool:
    shown = {k: (mask_phone(str(v)) if k == "phone" else v) for k, v in args.items()}
    pretty = ", ".join(f"{k}={v!r}" for k, v in shown.items())
    answer = input(f"{GREY}  [confirm] {tool_name}({pretty}) -- proceed? [Y/n] {RESET}").strip().lower()
    return answer in ("", "y", "yes")


def trace(name: str, args: dict[str, Any], result: dict[str, Any]) -> None:
    summary = (result.get("message") or result.get("reference")
               or f"{result.get('count', '')}").strip()
    flag = "" if result.get("ok", True) else f" [{result.get('error')}]"
    print(f"{GREY}  -> {name}({', '.join(args)}){flag} {summary}{RESET}")


def chat() -> None:
    from agent import ClinicAgent, load_env

    load_env()
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        sys.exit("Set GEMINI_API_KEY first, or run `python cli.py --selftest`.")

    guard = Guard(policy=Policy())
    agent = ClinicAgent(approve=confirm, on_tool=trace, guard=guard)
    print(f"{BOLD}Lakeview Family Clinic -- appointments{RESET}  (Ctrl-C to leave)")
    print(f"{GREY}session {guard.session_id} | audit -> {guard.audit_path}{RESET}\n")
    print("Agent: Hello! I can book, move or cancel an appointment for you. How can I help?\n")
    while True:
        try:
            text = input(f"{BOLD}You:{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAgent: Take care.")
            return
        if not text:
            continue
        if text.lower() in {"quit", "exit", "bye"}:
            print("Agent: Take care.")
            return
        print(f"\n{BOLD}Agent:{RESET} {agent.send(text)}\n")


def show_audit(limit: int = 20) -> None:
    path = guardrails.AUDIT_LOG
    if not os.path.exists(path):
        print(f"No audit log yet at {path}")
        return
    lines = open(path, encoding="utf-8").read().splitlines()[-limit:]
    print(f"{BOLD}Last {len(lines)} audited tool calls{RESET}  ({path})")
    for line in lines:
        r = json.loads(line)
        status = "ok" if r["ok"] else f"BLOCKED {r['error']}"
        print(f"  {r['ts']}  {r['session']}  {r['tool']:<22} {status:<28} {r['args']}")


def selftest() -> None:
    """Drives the tools the way the model would, so the backend can be checked offline."""
    clinic.seed(reset=True)
    print("1. specialties:", toolmod.run_tool("list_specialties", {})["specialties"][:2], "...")

    found = toolmod.run_tool("find_available_slots", {"specialty": "Pediatrics", "limit": 3})
    print(f"2. {found['count']} pediatric slots; first:", found["slots"][0]["when"],
          "with", found["slots"][0]["doctor"])

    slot_id = found["slots"][0]["slot_id"]
    booked = toolmod.run_tool("book_appointment", {
        "slot_id": slot_id, "patient_name": "Asha Pillai",
        "phone": "+91 98200 11223", "reason": "child has a persistent cough"})
    print("3. booked:", booked["reference"], booked["when"])
    assert booked["ok"]

    again = toolmod.run_tool("book_appointment", {
        "slot_id": slot_id, "patient_name": "Someone Else", "phone": "+91 99999 00000"})
    print("4. double-booking blocked:", again["error"])
    assert again["error"] == "slot_taken"

    mine = toolmod.run_tool("lookup_appointments", {"phone": "98200 11223"})   # unformatted
    print("5. lookup by unformatted number:", mine["appointments"][0]["reference"])
    assert len(mine["appointments"]) == 1

    later = toolmod.run_tool("find_available_slots", {"specialty": "Pediatrics", "limit": 5})
    moved = toolmod.run_tool("reschedule_appointment", {
        "reference": booked["reference"], "new_slot_id": later["slots"][1]["slot_id"]})
    print("6. rescheduled to:", moved.get("when"), "ref", moved.get("reference"))
    assert moved["ok"] and moved["previous_reference"] == booked["reference"]

    cancelled = toolmod.run_tool("cancel_appointment", {"reference": moved["reference"]})
    print("7. cancelled:", cancelled["status"])
    assert cancelled["ok"]

    # ---- guardrail layer -------------------------------------------------
    guard = Guard()
    blocked = toolmod.run_tool("lookup_appointments", {"phone": "+91 98200 11223"}, guard=guard)
    print("8. unverified read blocked:", blocked["error"])
    assert blocked["error"] == "not_verified"

    fresh = toolmod.run_tool("find_available_slots", {"specialty": "Dermatology", "limit": 1})
    toolmod.run_tool("book_appointment", {
        "slot_id": fresh["slots"][0]["slot_id"], "patient_name": "Asha Pillai",
        "phone": "+91 98200 11223", "reason": "rash"}, guard=guard)
    wrong = toolmod.run_tool("verify_caller", {
        "phone": "+91 98200 11223", "patient_name": "Not The Patient"}, guard=guard)
    print("9. wrong name rejected:", wrong["error"])
    assert wrong["error"] == "no_match"

    right = toolmod.run_tool("verify_caller", {
        "phone": "+91 98200 11223", "patient_name": "Asha Pillai"}, guard=guard)
    assert right["ok"] and "_phone" not in right
    seen = toolmod.run_tool("lookup_appointments", {"phone": "+91 98200 11223"}, guard=guard)
    print("10. verified read:", seen["appointments"][0]["reference"])
    assert len(seen["appointments"]) == 1

    print(f"\nAll backend + guardrail checks passed.  Audit: {guard.audit_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clinic appointment agent")
    parser.add_argument("--web", action="store_true", help="launch the interactive web UI")
    parser.add_argument("--port", type=int, default=8000, help="port for --web (default 8000)")
    parser.add_argument("--seed", action="store_true", help="rebuild the demo database")
    parser.add_argument("--selftest", action="store_true", help="run the tools without an API key")
    parser.add_argument("--audit", action="store_true", help="print the audit trail")
    opts = parser.parse_args()

    if opts.web:
        import web
        web.serve(port=opts.port)
    elif opts.seed:
        clinic.seed(reset=True)
        print(f"Seeded {clinic.DB_PATH}")
    elif opts.selftest:
        selftest()
    elif opts.audit:
        show_audit()
    else:
        chat()
