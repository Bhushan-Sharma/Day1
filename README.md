# Booking Agent (LangChain + LangGraph)

A tool-calling AI agent that books clinic appointments and places flower orders through
natural conversation. One central agent does intent detection and routing; **clinic** and
**florist** logic are kept separate (own tools, own JSON playbook, own workflow class).

```
you> I want to book a dental cleaning appointment.     agent> Which date would you prefer?
you> Tomorrow                                          agent> What time would you prefer — morning, afternoon, or a specific time?
you> Morning                                           agent> I found an available slot: … Would you like me to confirm this booking? (yes / no)
you> Yes                                               agent> ✅ Your appointment is booked and verified in our system. Reference: APT-…
```

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Works immediately, no API key needed (offline rule-based NLU):
python main.py --env clinic  --user P001        # demo patient Alice Johnson
python main.py --env florist --user C001        # demo customer Carol White
python main.py                                  # environment unknown -> agent asks / infers
streamlit run streamlit_app.py                  # chat UI

# With Claude doing the language understanding:
export ANTHROPIC_API_KEY=sk-ant-...             # LLM_PROVIDER=auto picks Claude when a key exists
python main.py --env clinic --user P001

pytest                                          # 64 tests, all offline, ~5 s
```

### Configuration (environment variables or `.env`)

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `auto` | `anthropic`, `openai` (needs `langchain-openai`), `mock` (offline), or `auto` (Claude if a key is set, else offline) |
| `ANTHROPIC_API_KEY` | – | Claude credentials |
| `LLM_MODEL` | `claude-opus-5-5` | Any model id for the chosen provider |
| `LLM_TIMEOUT_SECONDS` | `30` | LLM call timeout |
| `MAX_RETRIES` | `2` | Retries for *transient* tool failures only |
| `RETRY_BACKOFF_SECONDS` | `0.5` | Backoff between retries |
| `BOOKING_DB_PATH` | `data/booking.db` | SQLite file (created + seeded on first use) |
| `LOG_LEVEL` / `LOG_FILE` | `INFO` / `logs/agent.log` | Logging |
| `BOOKING_AGENT_TODAY` | – | Pin "today" (YYYY-MM-DD) for reproducible demos/tests |

Demo data: patients `P001`, `P002`; customers `C001`, `C002`; 5 clinic services, 5 doctors, 14 days of
30-minute slots; 9 flower products (red/white/pink roses, tulips, sunflowers, lilies, orchids, carnations, bouquet).

## Architecture

```
START → intent_detection → environment_context → domain_routing ─┬→ response_generation   (clarify / out-of-scope / help)
                                                                  ├→ clinic_booking  ─┐
                                                                  └→ florist_ordering ┤   (domain planner nodes)
        ┌──────────────────────────────────────────────────────────────────────────────┘
        ├ collect  → information_collection ───────────────────────────────→ response_generation → END
        ├ tool     → tool_execution ─ok→ back to the planner;  ─error→ error_handling
        ├ validate → validation ─ok→ response_generation;      ─error→ error_handling
        └ respond  → response_generation
   error_handling ─ retry → tool_execution | validation     ─ replan → planner     ─ respond → response_generation
```

| Node | Job |
|---|---|
| `intent_detection` | LLM + Pydantic structured output → `IntentResult` (intent, domain, entities, yes/no). Never answers the user. |
| `environment_context` | Resolves the **explicit** runtime environment, loads the logged-in patient/customer from app context, resets state on environment change. |
| `domain_routing` | Conditional routing: clarify (unknown domain), out-of-scope (message belongs to the other app), help, or the domain planner. |
| `clinic_booking` / `florist_ordering` | Apply the turn (merge entities, handle confirm/cancel) and walk the **playbook** to the next unsatisfied step. |
| `information_collection` | Asks only for what is still missing. |
| `tool_execution` | Calls the tool the playbook names; stores the result. |
| `validation` | After a write, **re-reads the database** with an independent tool and verifies the record. |
| `error_handling` | Classifies the failure → retry / re-plan / tell the user honestly. |
| `response_generation` | Renders the reply from templates + verified data. |

**State** (`state.py`): conversation `messages`, `environment`/`user_id`/`domain`, extracted `slots`, tool `results`,
`pending_action` (the exact operation awaiting confirmation), `stage`, `booking_status`, `booking`. A LangGraph
`MemorySaver` keeps it per `thread_id`, so multi-turn conversations just work.

**Playbooks** (`playbooks/*.json`) are data: slots (prompt, validator, what to invalidate when changed), ordered steps
(`collect`, `tool`, `select`, `confirm`, `validate`, `respond`), tool arguments (`$slots.x`, `$results.y.z`,
`$pending.…`) and message templates. They are validated at load time against the real tool registry, and a playbook
whose write step is not preceded by a confirm step **fails to load**.

### How the safety requirements are met

| Requirement | Mechanism |
|---|---|
| Explicit confirmation before any write | The confirm step creates a `pending_action`; only a bare "yes" while it is pending (and no detail changed in the same message) sets `confirmed`. Anything else re-asks. Changing any slot discards the pending action and re-proposes. |
| Never pretend success | The success message is only produced by the `validation` node after `validate_appointment` / `validate_order` re-read the DB and matched what the user confirmed. If verification fails or is unavailable the reply says so and the status is `failed`/`unverified`. |
| No duplicates on retry | Every write carries an `idempotency_key` (UUID created when the confirmation is proposed, reused by all retries); the DB has a `UNIQUE` constraint on it. A retry after a *committed* write returns the existing record. Slots are claimed with `UPDATE … WHERE is_booked = 0`; stock with `… WHERE stock >= ?`. |
| Retry only transient failures (max 2) | Error taxonomy in `tools/base.py`: `transient` → retry; `invalid_input` → never retried, the offending slot is cleared and re-asked; `conflict`/`unavailable` → re-plan (e.g. slot just taken → new proposal); `validation_failed`/`internal` → honest failure. After retries are exhausted the agent reconciles by idempotency key before saying "nothing was booked". |
| Environment is explicit | `agent.chat(..., environment="clinic")`. The LLM's domain guess is only used when the host says `unknown`; a clinic app asked for roses answers "I can only help with clinic requests". |
| Don't re-ask known info | Slots persist across turns; the logged-in user is loaded from app context; several answers in one message are all consumed. |

## Project layout

```
main.py  streamlit_app.py  agent.py  graph.py  state.py  config.py  prompts.py
llm.py (LLM factory)  intent.py (LLM + rule-based detectors)  parsing.py (dates/times/phones)  playbook.py (loader)
workflows/   base.py (generic playbook engine)  clinic.py  florist.py
tools/       base.py (envelope, errors, fault injector)  clinic_tools.py  florist_tools.py
playbooks/   clinic.json  florist.json
database/    db.py (connection, seed)  models.py (schema + Pydantic models)
tests/       test_clinic.py  test_florist.py  test_intent.py  test_playbooks.py  conftest.py
```

## Tests

`pytest` runs fully offline (rule-based NLU, temp SQLite DB, pinned date, zero backoff). The six required scenarios:

| # | Scenario | Where |
|---|---|---|
| 1 | Dental cleaning → books after confirmation | `test_clinic.py::test_1_*` |
| 2 | 20 red roses → orders after confirmation | `test_florist.py::test_2_*` |
| 3 | "I want to make a booking" with unknown environment → clarification | `test_intent.py::test_3_*` |
| 4 | Unavailable slot → alternatives | `test_clinic.py::test_4_*` |
| 5 | Tool error → safe retry (transient, after-commit, exhausted, invalid-input-not-retried) | `test_*::test_5_*` |
| 6 | Change of mind before confirmation → nothing created | `test_*::test_6_*` |

Failure injection for demos: `from tools.base import faults; faults.fail_next("book_appointment", times=1, phase="after_commit")`.
`pytest -m live` additionally runs a real-Claude intent test when `ANTHROPIC_API_KEY` is set.

## Design decisions & assumptions

* **Playbook-driven tool calling, not free-form.** The LLM understands language (structured output); the playbook decides which
  tool runs next. Writes are never left to model discretion. Tools are real LangChain `StructuredTool`s with Pydantic arg schemas.
* **Structured output uses `method="json_schema"`** (native structured outputs) first, with tool-calling as a second attempt, because
  newer Claude models reject forced `tool_choice`. If the LLM fails entirely, the agent falls back to the rule-based detector.
* **Replies are template-rendered**, not LLM-generated, so a confirmation can only ever contain database-verified facts.
* **Stock is checked after quantity is known** (the spec lists it first, but it needs the quantity). One product per order.
* **The demo clinic is open every day** so "tomorrow" always has slots; a deterministic ~1/6 of slots is pre-booked.
* **Cancelling an already-confirmed booking is not implemented** — the agent says so rather than pretending.
* Money is stored in cents; delivery is $5, free from $100.
* Phone lookups match on exact digits; there is no authentication — `user_id` is trusted application context.

## Known limitations

* The live Claude path (`LLMIntentDetector` → `ChatAnthropic.with_structured_output`) is covered by unit tests with a fake model
  and one skipped-without-key live test; it was **not exercised against the real API** during development.
* The offline rule-based NLU is keyword-based (e.g. "how long do roses last?" mid-order reads "roses" as a product change). Claude handles
  this properly; the safety properties hold either way because writes require explicit confirmation.
* `MemorySaver` is in-process: conversations are lost on restart. Swap in `langgraph-checkpoint-sqlite`/Postgres for persistence.

## Adding a new domain

1. `tools/<domain>_tools.py` — tools returning the standard envelope; register in `tools/__init__.py`.
2. `playbooks/<domain>.json` — slots, steps, messages.
3. `workflows/<domain>.py` — subclass `BaseWorkflow` (slot validators, `select` handlers, wording); register in `workflows/__init__.py`.
4. Add the value to `config.Environment`. The graph builds the new planner node automatically.
