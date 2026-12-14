# Universal Agent Platform

An agentic AI platform that understands natural-language requests, retrieves real-time
information through registered tools, and performs **user-confirmed** real-world actions
(bookings) through verified provider integrations.

See [docs/architecture.md](docs/architecture.md) for the approved architecture and roadmap.

## Status

| Phase | Scope | State |
|---|---|---|
| 1 | Foundation: FastAPI, PostgreSQL, Alembic, Redis, logging, errors, SPA shell, CI | ✅ done |
| 2 | LLM gateway (Gemini, Anthropic, OpenAI, fallback) + real streaming chat, no login | ✅ done |
| 3 | LangGraph orchestrator: triage, domain routing, Postgres checkpoints | ✅ done (base) |
| 4 | Tool framework: registry, executor, audit log, agent tool loop, built-in tools | ✅ done |
| 5 | Real-time information: weather, exchange rates, news, with data cards | ✅ done |
| 6 | Action proposals and user confirmation; chat keeps working without the database | ✅ done |
| 7 | Restaurant discovery (OpenStreetMap) and a guided booking workflow | ✅ done (real booking needs a provider, see below) |
| 8 | MVP hardening: injection tests, log redaction, evals, tracing, browser E2E, deploy images; web search and clinic finder | ✅ done |
| 9 | Healthcare appointments (needs a provider) | next |

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 (async) + asyncpg, Alembic, PostgreSQL 16, Redis 7, structlog, uv
- **Frontend:** React 19 + TypeScript, Vite, React Router, TanStack Query, Tailwind CSS 4, typed client generated from OpenAPI

## How to run

**You do not need a database, Redis or Docker to use the app.** They add saved chats and
rate limits; without them the assistant still answers, uses its tools (weather, web
search, clinics, restaurants, exchange rates) and needs no login.

| | Option A: no Docker | Option B: with Docker (recommended) | Option C: everything in Docker |
|---|---|---|---|
| Needs | Python 3.12, Node 20+, an AI key | + Docker | Docker, an AI key |
| Chat, tools, web search | ✅ | ✅ | ✅ |
| No login | ✅ | ✅ | ✅ |
| Saved chats and sidebar | ❌ kept only in the browser tab, lost on refresh | ✅ | ✅ |
| Restaurant booking (confirm card) | ❌ paused | ✅ | ✅ |
| Rate limits, tool cache | per-IP limit in memory only | ✅ Redis | ✅ Redis |
| Open | http://localhost:5173 | http://localhost:5173 | http://localhost:8080 |

### First time only (A and B)

```bash
cp backend/.env.example backend/.env  # then put your key in GEMINI_API_KEY=
cp frontend/.env.example frontend/.env
cd backend && uv sync                 # creates backend/.venv (pip install uv, if missing)
cd ../frontend && npm install
```

Settings files: **`backend/.env`** holds every key and setting (AI keys, database,
Redis, web search). **`frontend/.env`** has one setting, `VITE_API_PROXY`: where `npm run dev` sends `/api`
(default `http://localhost:8000`; change it if your backend runs on another port). Never put secrets
in the frontend: the browser can see them.

The backend is Python: `npm` commands only work in `frontend/`. If you move or rename the
project folder, delete `backend/.venv` and run `uv sync` again (it stores absolute paths).

### Option A: without Docker, database or Redis

Two terminals:

```bash
cd backend && source .venv/bin/activate && uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend && npm run dev
```

Open http://localhost:5173. A yellow bar says *"Saved chats are unavailable right now"*:
that is no-history mode and it is expected. Chat normally. The backend waits a few
seconds for the database at startup, logs a warning, and carries on;
`http://localhost:8000/api/v1/health/ready` shows `"degraded"`. See
[Without the database](#without-the-database) for exactly what changes.

### Option B: with Docker for PostgreSQL and Redis

```bash
docker compose up -d postgres redis   # PostgreSQL on :5433, Redis on :6380
cd backend && .venv/bin/alembic upgrade head
```

Then start the backend and frontend exactly as in Option A. No yellow bar this time:
chats are saved and appear in the sidebar. After a reboot only the first command is
needed again. `docker compose stop` stops the services; your data is kept.

With `make` and `uv` installed the same steps are `make setup`, `make services`,
`make migrate`, `make backend`, `make frontend`.

### Option C: the whole stack in Docker

```bash
docker compose --profile full up -d --build     # or: make stack
```

Open http://localhost:8080 (nginx serving the built UI, backend, PostgreSQL, Redis).

### The AI key

Set at least one key in `backend/.env`: `GEMINI_API_KEY` (with `LLM_PRIMARY_PROVIDER=gemini`),
`ANTHROPIC_API_KEY` or `OPENAI_API_KEY`. Restart the backend after changing it. With no
key, chat answers 503 "No AI provider is configured"; with a wrong key every reply shows
*"This reply could not be generated"* and the backend log says `API key not valid`.

## Checks

```bash
make check      # ruff, mypy --strict, pytest (real Postgres), tsc, vitest
make api-types  # regenerate frontend/src/api/schema.d.ts after changing backend schemas
```

Model evals (real LLM calls, so not part of `make check`): golden cases for routing and
booking-detail extraction, with a fixed clock, scored in code:

```bash
cd backend && uv run python -m app.evals            # all suites, fails below 85 %
cd backend && uv run python -m app.evals --suite extraction
```

A case that fails because the provider was busy (503/429) shows `call failed`; rerun later.
In GitHub, the "Model evals" workflow runs them by hand (needs the `GEMINI_API_KEY` secret).

Browser end-to-end tests (Playwright) drive the real app: FastAPI, PostgreSQL, Redis and
the built UI, with an **offline scripted LLM** (`LLM_SCRIPTED=true`, refused in
production), so they are deterministic and free. They use their own database
(`uap_e2e`, created automatically) and ports (API 8010, UI 5174):

```bash
make services && make e2e     # locally uses your installed Chrome
```

Covered: chatting without an account and the chat surviving a reload; a tool call with
its activity line; rename and delete; one visitor cannot open another's chat; the
no-database mode. They run in CI on every push.

Backend tests run against the `uap_test` database (created automatically by the Compose
Postgres init script) and Redis DB 15.

## Layout

```
backend/
  app/core/        config, logging, problem+json errors, security, clock
  app/db/          SQLAlchemy base, models, repositories, session, redis
  app/llm/         provider-independent gateway (Gemini, Anthropic, OpenAI), fallback
  app/orchestrator/ LangGraph root graph, triage, domain registry, prompts, checkpointer
  app/tools/       tool contract, registry, executor, HTTP adapter base, built-in tools
  app/actions/     proposals: freezing side-effecting tool calls until the user confirms
  app/api/v1/      routes (thin) → app/services/ (business logic, owns transactions)
  app/schemas/     Pydantic request/response models
  migrations/      Alembic (async)
frontend/
  src/api/         generated OpenAPI types, fetch client (auto guest session), SSE chat stream
  src/features/    session (guest), conversations (sidebar, queries), chat (streaming UI)
  src/components/  UI primitives
```

## API (v1)

| Method | Path | Notes |
|---|---|---|
| GET | `/api/v1/health/live`, `/api/v1/health/ready` | readiness checks PostgreSQL + Redis |
| POST | `/api/v1/session` | start/resume the guest session (httpOnly cookie), no login |
| DELETE | `/api/v1/session` | forget this browser |
| GET/PATCH | `/api/v1/me` | name, timezone |
| POST/GET | `/api/v1/conversations` | create / list (cursor `before`) |
| GET/PATCH/DELETE | `/api/v1/conversations/{id}` | get / rename / archive |
| GET | `/api/v1/conversations/{id}/messages` | history (assistant messages carry `tool_activity` blocks) |
| GET | `/api/v1/tools` | tools the agent can use now (name, schema, side-effect level, source) |
| GET | `/api/v1/actions/{id}` | a proposed action and its status |
| POST | `/api/v1/actions/{id}/confirm` | run it (body: `args_hash` from the card; FINANCIAL also `confirm_total`) |
| POST | `/api/v1/actions/{id}/cancel` | cancel it |
| POST | `/api/v1/chat/stateless` | chat with **no database and no session**: the browser sends the conversation, nothing is stored, read-only tools only |
| POST | `/api/v1/conversations/{id}/messages` | send; **SSE stream**: `user_message`, `status`, `tool_result`, `block`, `delta`, `assistant_message`, `title`, `error`, `done` |

Errors are RFC 9457 `application/problem+json` with a `code` and `request_id`.

## How a chat turn works

1. Guards: ownership, message length, provider configured, rate limits (per guest per
   minute/day), per-conversation Redis lock (one reply at a time).
2. The user message is stored, then the LangGraph root graph runs:
   `triage` (one structured call on the fast model: domain, intent, entities, missing
   details) → `general_answer` or `capability_gap` → streamed reply.
3. Domains are declared in `app/orchestrator/domains.py`. Live data and bookings are
   registered but not available yet, so the agent recognises those requests and says
   honestly that it cannot do them yet instead of inventing data or fake bookings.
4. The reply is stored with provider, model, token usage, latency and triage result.
   A stopped/disconnected stream is saved as `interrupted`; provider failures as `error`
   (excluded from future context). The first reply also generates a title.
5. Graph state is checkpointed in PostgreSQL per conversation (resumable task state for
   Phase 6); chat history lives only in the `messages` table.

## Tools

The agent can only call **registered** tools (`app/tools/catalog.py`); it never runs code
or makes arbitrary HTTP requests. Each tool declares typed input/output models, a
side-effect level, timeout, retry and cache policy, a data source and redacted fields.

The executor (`app/tools/executor.py`) enforces, for every call: registered and allowed in
the current domain → READ-only (WRITE/FINANCIAL tools need a confirmed action, Phase 6) →
input validation → cache → timeout + retries for transient errors → output validation →
audit row in `tool_executions` (inputs redacted). Results go back to the model labelled as
untrusted data; the UI shows which tools ran and their source. The loop is bounded
(`AGENT_MAX_TOOL_ROUNDS`, default 4; the last round must answer).

| Tool | Domain | Source |
|---|---|---|
| `get_current_time` | general | system clock + IANA tz database |
| `calculate` | general | built-in exact arithmetic (restricted AST, no `eval`) |
| `get_weather` | realtime_info | [Open-Meteo](https://open-meteo.com) geocoding + forecast (no key), cached 10 min |
| `get_exchange_rate` | realtime_info | ECB daily reference rates via [Frankfurter](https://frankfurter.dev) (no key), cached 1 h |
| `search_restaurants` | restaurant_booking | OpenStreetMap, no key needed: Nominatim (≤ 1 request/s), falling back to Overpass; [Geoapify](https://www.geoapify.com) instead when `GEOAPIFY_API_KEY` is set. Cached 6 h |
| `web_search` | every topic | live web via [Tavily](https://tavily.com) when `TAVILY_API_KEY` is set; otherwise Wikipedia search (encyclopedic, not live news, and labelled so). Cached 30 min. **No 18+ content:** adult queries are refused and adult results dropped |
| `read_wikipedia_article` | every topic | reads one section of an English Wikipedia article, tables included (e.g. an airport's *Airlines and destinations*). Only en.wikipedia.org is contacted. Cached 6 h |

Topics the platform cannot act on yet (flights, hotels, shopping) still get these research tools, read-only: the agent can say which airlines fly a route, but never books.
| `find_healthcare` | healthcare_appointment | OpenStreetMap clinics, hospitals, doctors, dentists, pharmacies (no key); specialty matches first, vets excluded. Cached 6 h |
| `search_news` | realtime_info | [GNews](https://gnews.io), **only when `GNEWS_API_KEY` is set**, cached 15 min |

The live-data tools are offered in the `general` domain too, so a misrouted question still
gets real data. Successful results become typed data cards (`weather`, `exchange_rate`,
`news` blocks) streamed as `block` events and stored on the reply, each with source and
retrieval time. Exchange rates are reference rates, not live market quotes; the tool and
card say so. Stock prices and flight status are not connected and the agent says so.

Mock tools (fake data) exist only when `ENABLE_MOCK_TOOLS=true`, are labelled as mock in
results and UI, and are refused in production.

## Restaurants

**Search** uses OpenStreetMap data: name, cuisine, distance, address, opening hours,
phone, website and the `reservation` tag when listed. Community data can be missing or
outdated; the card and the agent say so.

- Without a key, OpenStreetMap's **Nominatim** search is used (requests spaced ≥ 1 s
  apart with an identifying User-Agent, per its usage policy). If it is down, the public
  **Overpass** server is tried; Overpass is often at capacity, so after a failure it rests
  for a minute.
- Both public services are meant for low volume. For heavy traffic, set
  `GEOAPIFY_API_KEY` (free tier) or run your own Overpass instance and set `OVERPASS_URL`.

**Booking** is a deterministic workflow (`app/orchestrator/booking.py`), not free-form
tool calling:

1. a small model call extracts only the details the user stated (restaurant, city,
   date, time, party size, name, requests)
2. code merges them into a draft kept in the conversation's LangGraph state, so details
   carry across turns, and validates it (date not past, ≤ 90 days ahead, ≥ 30 min lead
   time, 1–20 guests)
3. the reply asks for what is missing or wrong
4. only when the draft is complete, valid and the user explicitly asks to book does code
   create the action proposal from the draft. The booking tool is never offered to the
   model

There is no public restaurant-booking API, so **no real booking provider is connected**.
Without one, the agent helps the user book directly (phone, website from search). With
`ENABLE_MOCK_TOOLS=true` (development only) the full flow ends in the clearly-labelled
mock booking. Connecting a real provider = one WRITE tool named `book_restaurant_table`
with the same input, passing the proposal id as idempotency key.

## Health questions

The agent is not a doctor and the prompt says so explicitly:

- possible emergencies (chest pain, breathing trouble, stroke signs, severe bleeding,
  self-harm...) get "call 112 / go to the emergency department" first
- otherwise it asks only for what is missing: **where** (area and city) and **what the
  problem is**, in a few words
- it suggests the kind of doctor (skin → dermatologist, teeth → dentist...) as a
  suggestion, never a diagnosis, never medicines or doses
- `find_healthcare` lists real nearby places with phone, website and map links;
  appointment booking is not connected, so it tells the user to call

Locations like "Sector 22, Chandigarh" are resolved by OpenStreetMap (neighbourhood
level); a bare area name that only matches a district abroad makes the tool ask for
the city instead of guessing, and plain city names prefer the user's own country.

## Actions need your confirmation

The agent never performs a side effect itself. When it calls a WRITE/FINANCIAL tool, the
call becomes an **action proposal** (`action_proposals` table) and the reply shows a
confirmation card. Only `POST /actions/{id}/confirm`, sent by the user's own browser,
runs it:

- the exact validated arguments are frozen at proposal time and hashed; the card's
  `args_hash` must match, and the tool runs with the *stored* arguments (never
  regenerated by the LLM). FINANCIAL actions must also echo the exact total
- proposals expire (15 min by default); a newer proposal for the same tool replaces an
  older pending one; at most one proposal per reply
- an atomic `pending → executing` update means a double click or two tabs run it once;
  the conversation lock keeps it from interleaving with a streaming reply
- the proposal id is the idempotency key passed to the provider; exactly one attempt
- outcomes: `succeeded`, `failed` (provider definitely refused), or
  `pending_verification` (timeout or garbled answer: the user is told not to retry; a
  reconciliation job per provider arrives with the real integrations)
- the outcome is added to the conversation as a message, so the agent knows what happened

Real booking integrations start in Phase 7. To try the flow now, set
`ENABLE_MOCK_TOOLS=true` (development only, refused in production): a clearly-labelled
mock `book_restaurant_table` tool becomes available and books nothing.

## Without the database

The chat is open to anyone, so a PostgreSQL outage does not take it down:

- the backend starts anyway (it waits about 5 s for the database, then continues)
- database-backed endpoints answer `503 database_unavailable` instead of failing
- the frontend then switches to **no-history mode** automatically (also mid-use; a
  message that just failed is re-sent there). The conversation lives in that browser tab
  and is sent with each request to `POST /api/v1/chat/stateless`
- read-only tools (time, maths, weather, rates, news) keep working; their audit log
  entries are skipped while the database is down; bookings are paused
- per-IP rate limits still apply (in process memory if Redis is down too)
- Redis down counts the same as the database down: the app switches to no-history mode
- "Try saved chats again" returns to normal mode once the database is back. Restart the
  backend after an outage at startup to use persistent workflow state again

## No login

Anyone can use the app. Each new browser gets a guest user and a 180-day httpOnly,
SameSite=Lax session cookie (only its SHA-256 hash is stored). Cross-site writes are
rejected. Because there is no login, cost is protected by rate limits; history is
per-browser (clearing cookies starts fresh).

## Security hardening

- `tests/test_security.py`: injected instructions inside tool data cannot trigger a
  booking (results are labelled untrusted, side-effect tools are never offered to the
  model, proposals come only from validated details); no system-role injection; size
  limits; cross-site confirms blocked.
- Logs: every configured secret value, and `key=` / `token=` / `Bearer` patterns, are
  redacted from all log lines, tracebacks included, for both structlog and stdlib loggers.
- LLM resilience: one SDK retry per model, then the next provider, then each provider's
  lighter model (e.g. `gemini-3.5-flash-lite` when `gemini-3.8-flash` is overloaded).

## Tracing

OpenTelemetry, off unless `OTEL_EXPORTER_OTLP_ENDPOINT` is set (OTLP over HTTP):

```bash
make tracing                                   # Jaeger, UI on http://localhost:16686
# backend/.env:  OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
```

One trace per request: FastAPI's server span (continues an incoming `traceparent`, stays
open until a streamed reply ends) → `chat.turn` → `llm.structured` / `llm.stream` /
`tool.execute`. Spans record route, status, domain, provider, model, tokens, tool name
and outcome, and `llm.failed_providers` when a fallback was used. **No message text,
tool arguments or personal data.** The trace id is in every log line of the request and
in the `X-Trace-ID` response header.

## Deploy (Docker)

```bash
docker compose --profile full up -d --build    # app on http://localhost:8080
```

- `backend`: non-root, runs migrations then uvicorn; not published, only nginx reaches
  it, so it trusts `X-Forwarded-For` and per-IP limits see real client addresses.
- `frontend`: nginx serves the built app with strict security headers (CSP, no
  framing), proxies `/api` with buffering off so replies stream.
- Both images are built in CI. The stack reads secrets from `backend/.env`.

## External services

| Service | Needed for | Access |
|---|---|---|
| Google Gemini / Anthropic / OpenAI | chat (at least one) | paid API key |
| Tavily | live web search (optional) | free tier, 1,000 searches/month, `TAVILY_API_KEY` |
| OpenStreetMap Nominatim / Overpass | restaurants, clinics, place lookup | no key, low volume only |
