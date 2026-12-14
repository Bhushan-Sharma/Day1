# Interactive AI Booking Agent — Clinic & Flourish

A tool-using AI agent that understands natural-language booking requests, works out which business
they concern, gets real availability from backend APIs, asks only for missing details, and completes the
booking only after the user explicitly confirms it.

- **Clinic environment:** books medical appointments (appointment types, providers, slots, patients).
- **Flourish environment:** books seats in classes and workshops (classes, sessions, seats, customers, prices).

The same agent architecture serves both. Each business has its own playbook, tools, validation rules
and API client, and they never mix.

---

## Quick start

Requires Python 3.9+.

```bash
cd booking-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,openai]"

# 1. No API key needed: run the tests and the scripted walkthrough
pytest                                   # 65 tests; 2 live-LLM tests skipped by default
python -m booking_agent.app.demo         # full clinic + Flourish conversations, printed

# 2. Talk to the real agent (Claude by default)
ant auth login                           # or: export ANTHROPIC_API_KEY=...
python -m booking_agent.app.cli --env clinic --show-tools
python -m booking_agent.app.cli --env flourish
python -m booking_agent.app.cli --env auto      # shared portal: the agent asks which business

# 3. Web UI + HTTP API
uvicorn booking_agent.app.server:app --reload   # open http://localhost:8000
```

Mobile app: open **http://localhost:8000/m** on a phone (same Wi-Fi: start uvicorn with
`--host 0.0.0.0` and use your computer's IP). See [Mobile app](#mobile-app). To use OpenAI, set `LLM_PROVIDER=openai` and `OPENAI_API_KEY`.

> If Claude Code warns that its own `/login` is expiring, run `/login` before `ant auth login`.
> Otherwise Claude Code may switch to the Console sign-in, which bills the conversation to that
> Console organization.

---

## Configuration (`.env` or environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `anthropic` | `anthropic`, `openai`, `grok` (xAI) or `groq` |
| `ANTHROPIC_MODEL` | `claude-opus-5-5` | Claude model |
| `ANTHROPIC_EFFORT` | `medium` | `low` / `medium` / `high`: how much reasoning Claude does per step |
| `ANTHROPIC_FALLBACKS` | `default` | Server-side refusal fallback (beta); `off` to disable |
| `OPENAI_MODEL` | `gpt-4.1` | OpenAI model |
| `GROK_MODEL` | `grok-4` | xAI Grok model (`LLM_PROVIDER=grok`, key in `XAI_API_KEY`) |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model (`LLM_PROVIDER=groq`, key in `GROQ_API_KEY`) |
| `ENVIRONMENT_TYPE` | `auto` | Default runtime environment for new sessions: `clinic`, `flourish` or `auto` |
| `BUSINESS_TIMEZONE` | `UTC` | Timezone used for "today", "tomorrow" and so on, e.g. `America/New_York` |
| `CLINIC_API_URL` | *(unset → in-process mock)* | Base URL of the real clinic backend |
| `FLOURISH_API_URL` | *(unset → in-process mock)* | Base URL of the real Flourish backend |
| `API_TIMEOUT_SECONDS` | `10` | Backend request timeout |

---

## Runtime environment

The **host application** decides the environment. The agent does not guess it from keywords.

| `environment_type` | Behaviour |
|---|---|
| `clinic` | Locked to the clinic. Only the clinic playbook and clinic tools are loaded. Flourish requests are politely declined. |
| `flourish` | Locked to Flourish. Only the Flourish playbook and tools are loaded. |
| `auto` | A shared portal. No business tools are available until the business is known. The agent asks if the request is ambiguous ("book an appointment" could be either), then calls `select_business_context`. Switching business later discards any unconfirmed booking. |

The environment can be set in three places:
- the CLI: `--env clinic`
- the HTTP API: `POST /api/sessions {"environment_type": "clinic"}`, or the `X-Environment-Type` header
- the `ENVIRONMENT_TYPE` default

---

## HTTP API

| Method | Path | Body / notes |
|---|---|---|
| `POST` | `/api/sessions` | `{"environment_type": "clinic"}` → session state incl. `session_id` |
| `POST` | `/api/chat` | `{"session_id": "...", "message": "..."}` → `{reply, tool_calls, state}` |
| `GET` | `/api/sessions/{id}` | environment, pending booking, completed bookings, last intent |
| `GET` | `/health` | provider and which backends are mocked |
| — | `/mock/clinic/*`, `/mock/flourish/*` | the in-process mock backends, for inspection |

```bash
SID=$(curl -s -XPOST localhost:8000/api/sessions -H 'Content-Type: application/json' \
      -d '{"environment_type":"clinic"}' | python -c 'import sys,json;print(json.load(sys.stdin)["session_id"])')
curl -s -XPOST localhost:8000/api/chat -H 'Content-Type: application/json' \
     -d "{\"session_id\":\"$SID\",\"message\":\"Show me available doctors tomorrow\"}"
```

---

## Mobile app

`/m` is a mobile-first web app. It can be added to the home screen: it ships a web app manifest and
an icon, and runs full screen.

- **Choosing the business:** a start screen asks *Clinic appointment / Flourish class / Not sure yet*.
  A host app that already knows its environment links to `/m?env=clinic` (or `flourish`, `auto`) and
  the start screen is skipped, which matches the runtime-environment rule.
- **Rich components from real tool results:** availability becomes tappable time-slot or session chips.
  A prepared booking becomes a summary card with **Confirm booking / Change / Cancel**. A completed
  booking becomes a confirmation card showing the backend reference. A lost slot becomes chips of the
  fresh alternatives. In the shared portal, an ambiguous question gets *Clinic / Flourish* quick replies.
- **Every tap sends an ordinary chat message.** *Confirm booking*, for example, sends "Yes, please
  confirm." So the agent and its server-side confirmation guard still decide everything. Buttons from
  earlier turns are disabled once you move on.
- **Shorter replies:** the app creates sessions with `client_ui: "rich"`, which tells the agent to keep
  text short and not repeat what the cards already show. The desktop UI, CLI and API default to
  `"text"`.
- **Also included:** the theme follows the active business (teal for clinic, orange for Flourish),
  light and dark mode, safe-area insets for notched phones, 44px tap targets, typing indicator, retry
  on network errors, and a **My bookings** sheet.

Files: `booking_agent/app/static/mobile.{html,css,js}`, `manifest.webmanifest`, `icon.svg`.
No build step and no framework.

## Mock vs. real integrations

**Nothing in this repo connects to a production system yet.** The two backends are mocks.

| Component | Status |
|---|---|
| LLM (Claude / OpenAI) | **Real** API integrations (`booking_agent/llm/`) |
| Clinic backend | **Mock**: `mock_backends/clinic_api.py` (FastAPI, in memory) |
| Flourish backend | **Mock**: `mock_backends/flourish_api.py` (FastAPI, in memory) |
| API clients | **Real** HTTP clients (`domains/*/client.py`) that work against any server with the same contract |
| Session store | In memory (`SessionStore`). Replace with Redis or a database for multiple server instances. |

The mocks behave like real systems rather than static fixtures:
- Clinic availability is computed from provider working hours. About 35% of slots are pre-booked.
- Flourish classes have capacity, and some sessions are sold out.
- Both enforce double-booking and duplicate-patient/customer rules, idempotency keys, booking-window
  rules and age rules.
- `POST /_admin/faults` simulates outages.

The seeding is deterministic, so tests are reproducible.

**To connect real backends:**
1. Set `CLINIC_API_URL` / `FLOURISH_API_URL`. The clients then call those servers over HTTP.
2. If the real API contract differs, change only `domains/<business>/client.py`, which maps the backend
   to the shapes the tools expect. Tools, playbooks and the agent stay the same.
3. Run the mocks standalone (`python -m mock_backends`, ports 8001/8002) to develop against HTTP
   endpoints. Use `tests/test_mock_backends.py` as a contract test for the real services.
4. Add authentication headers in `factory._http_client`, e.g. an API key from the environment.

---

## Project layout

```
booking_agent/
  core/
    agent.py          Reasoning loop: LLM ⇄ tools, bounded steps, graceful failures
    conversation.py   Conversation manager: sessions, history, pending/completed bookings
    runtime.py        Runtime context manager: environment_type, locking, clock/timezone
    intent.py         Intent classifier: advisory intent + business hint, flags ambiguity
    prompts.py        System prompt (core rules + active playbook) and per-turn context
    tools.py          Tool registry: per-environment exposure and execution
    booking_flow.py   Prepare → confirm → commit mechanics, idempotency
    guards.py         Deterministic explicit-confirmation check
  domains/
    clinic/           client.py · tools.py · validation.py · playbook.md
    flourish/         client.py · tools.py · validation.py · playbook.md
    shared_tools.py   select_business_context, discard_pending_booking
  playbooks/          Playbook manager + router playbook (business not yet known)
  llm/                anthropic_provider.py · openai_provider.py · scripted.py (tests/demo)
  integrations.py     Async HTTP base client, uniform ApiError mapping
  validation.py       Shared validators (dates, phone, email, names)
  app/                server.py (FastAPI) · cli.py · demo.py · static/ (mobile app + desktop UI)
mock_backends/        MOCK clinic + Flourish services
tests/                65 offline tests + optional live-LLM tests
docs/ARCHITECTURE.md  Design, request flow, safety model, extension guide
```

---

## Tests

```bash
pytest -q                                         # offline: all business logic, flows and guards
RUN_LIVE_LLM_TESTS=1 pytest tests/test_live_llm.py -s   # real Claude (or LLM_PROVIDER=openai)
```

| File | Covers |
|---|---|
| `test_clinic_flow.py` | The spec's example conversation end to end; no booking before "yes"; a hedged "yes, but…" is rejected; slot taken between summary and confirmation; duplicate confirmation; precise missing-info reporting; age rule; returning-patient lookup; backend outage; cancellation; status lookup |
| `test_flourish_flow.py` | Auto mode: ambiguous request → clarification → "the cooking class" disambiguation → 2-seat booking with system-computed price; insufficient seats with alternatives; seat-limit and age rules; duplicate booking; past dates |
| `test_runtime_isolation.py` | Each environment exposes only its own tools; cross-environment tool calls are refused; locked environments can't be switched; switching discards the pending booking; only the active playbook is in the prompt |
| `test_intent_and_guards.py` | Intent and business hints for every example in the requirements; confirmation detection |
| `test_mock_backends.py` | Backend contract: availability, conflicts, idempotency, rules, fault injection |
| `test_llm_providers.py` | Claude request shape (adaptive thinking, effort, fallbacks), exact replay of thinking blocks, refusal handling, OpenAI message mapping |
| `test_server.py` | HTTP API round trip, mounted mocks, environment validation |

In the flow tests, the LLM's decisions are scripted, but each step reads the real tool output, so
everything below the LLM is exercised for real. `test_live_llm.py` checks how the real model behaves.

---

## Known limitations / next steps

- Cancelling or rescheduling existing bookings is out of scope. The playbooks tell the agent to say so.
- Sessions live in process memory. Use a shared store for production.
- No authentication or user identity: patient and customer verification relies on DOB+phone/email or
  email lookup. Integrate with the host app's login for production.
- Reply streaming is not implemented. Each reply is returned once the agent loop finishes.
- The intent classifier is rule-based and advisory only. An LLM-based classifier can replace
  `IntentClassifier` behind the same interface.
