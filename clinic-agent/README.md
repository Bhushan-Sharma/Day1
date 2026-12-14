# Clinic Appointment Agent

A conversational agent that books, reschedules and cancels clinic appointments.
The model never invents availability — it can only act through tools that hit the
clinic's booking system, and every one of those calls passes a guardrail layer first.

```
cli.py              chat loop, offline self-test, audit viewer
web.py / ui.html    interactive web UI (chat, live schedule, human approval gate, audit)
agent.py            the agent: system prompt + tool-use loop + triage/output gates
guardrails.py       validation, identity, rate limits, triage, output checks, audit log
tools.py            tool schemas the model sees, and the guarded dispatcher
clinic_backend.py   the booking system (SQLite; swap for your real API)
test_guardrails.py  10 guardrail tests, each with the failure it prevents
test_agent_mock.py  7 agent-loop tests against a stubbed model (no API key)
```

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python cli.py --seed                  # create the demo clinic (6 doctors, 3 weeks of slots)
python cli.py --selftest              # backend + guardrails, no API key needed
python test_guardrails.py             # the guardrail suite
python test_agent_mock.py             # the agent loop, against a scripted fake model

export GEMINI_API_KEY=...
python cli.py                         # talk to the agent in terminal
python cli.py --web                   # launch the interactive web UI (http://127.0.0.1:8000)
python cli.py --audit                 # what the agent actually did
```

The three test commands need no API key and no network — they are the whole system
except the model's wording.

Sample conversation:

```
You: my daughter has had a cough for a week, can we see someone Monday morning?
  -> find_available_slots(specialty, date_from, part_of_day) 4
Agent: Dr. Meera Nair in Pediatrics has Monday 15 Dec at 9:30 AM or 11:00 AM.
       Which suits you? And what's the best number to reach you on?
You: 9:30 works. Asha Pillai, 98200 11223.
  [confirm] book_appointment(slot_id=142, patient_name='Asha Pillai', phone='***1223') -- proceed? [Y/n]
Agent: Booked — APT-261211-00142, Dr. Meera Nair, Room 201, Mon 15 Dec, 9:30 AM.
```

## How it works

Each patient turn goes to the model with eight tools attached. The model asks for a
tool, the guard validates and gates it, `run_tool` executes it against the database,
the result goes back as JSON, and the loop repeats (up to 8 rounds) until the model
answers in plain text — which is then checked before it reaches the patient.

| Tool | Purpose |
|---|---|
| `list_specialties` | departments and who works in them |
| `find_doctors` | look up by specialty or name |
| `find_available_slots` | open slots, soonest first — returns the `slot_id` needed to book |
| `book_appointment` | reserve a slot for a named patient |
| `verify_caller` | prove the caller owns a booking before it is read or changed |
| `lookup_appointments` | the verified caller's bookings |
| `cancel_appointment` | release a slot |
| `reschedule_appointment` | move a booking to a new slot, atomically |

## Guardrails

Nothing below depends on the model behaving well. Each rule is enforced in code and
covered by a test that shows the failure it prevents.

| # | Guardrail | Where | Prevents |
|---|---|---|---|
| 1 | Argument validation, phone normalisation, text truncation | `guardrails.validate_args` | malformed writes; `98200 11223` and `+91 98200 11223` splitting one patient in two |
| 2 | Free text is control-stripped, flattened, capped at 200 chars and returned as JSON | `guardrails.sanitise_text`, `agent._run_one` | a "reason for visit" being read back as an instruction (prompt injection) |
| 3 | `verify_caller` required before any booking is read or changed | `Guard.before_tool` | a caller hearing someone else's appointments |
| 4 | Reads forced to the verified number; a reference owned by someone else returns `not_found` | `Guard.before_tool` | enumeration of other patients' references |
| 5 | Human approval for every write, **fail closed** when no approver is configured | `agent._run_one` | unattended bookings nobody confirmed |
| 6 | Identical write calls refused inside a turn | `Guard.before_tool` | a stutter or retry double-booking a patient |
| 7 | Per-turn and per-session caps on calls, writes and lookups | `Guard.before_tool` | a runaway loop burning the clinic's calendar or your tokens |
| 8 | Deterministic emergency triage, run *before* the model sees the turn | `guardrails.triage` | a caller with chest pain or in crisis being handed a booking form |
| 9 | Reply blocked if it quotes a reference the database has no record of | `guardrails.check_reply` | a confirmed-sounding hallucination |
| 10 | Reply blocked if it gives dosing or medication advice | `guardrails.check_reply` | the desk practising medicine |
| 11 | 60-minute lead time; 60-minute change window; max 3 active bookings per number | `clinic_backend` | same-minute bookings, last-second cancellations, one number hoarding capacity |
| 12 | Reschedule is a single transaction | `clinic_backend.reschedule_appointment` | the old slot released and the new booking failing — patient left with nothing |
| 13 | Double-booking, past slots, same patient twice a day | `BEGIN IMMEDIATE` + in-transaction checks | two patients in one chair |
| 14 | Append-only JSONL audit of every call, PII minimised (`***1223`, `AP`, `<12 chars>`) | `Guard.audit` | no answer to "what did the agent do at 4pm?" |
| 15 | Tool-round cap with a staff hand-off | `agent.MAX_TOOL_ROUNDS` | an infinite loop instead of an answer |

Tunable limits live in `guardrails.Policy` and the constants at the top of
`clinic_backend.py`, so policy can be reviewed without reading the implementation.

## Connecting a real clinic system

`clinic_backend.py` is the only file that touches storage. Keep the function names and
return shapes, and replace the bodies with calls to your system — FHIR `Slot` /
`Appointment` resources, a practice-management API, or Google Calendar. `tools.py`,
`guardrails.py` and `agent.py` stay as they are.

Before going live you'll also want: a real identity check (the demo verifies phone +
name, which is weak — use an OTP), the audit log shipped to append-only storage rather
than a local file, per-caller rate limiting at the channel edge as well as in-process,
reminder/no-show handling, and clinician review of the triage word list, which is
deliberately over-inclusive and English-only. If patient data is in scope, the
deployment needs to meet HIPAA/DPDP requirements — including a BAA with any model
provider you send conversation text to.
