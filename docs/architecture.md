# Architecture (approved 2026-12-11)

## Key decisions

1. **Hybrid agent model.** Transactional domains (restaurant, healthcare, hotel) are
   deterministic LangGraph state machines; the LLM only extracts slots and writes text.
   Information queries use a bounded, read-only tool-calling loop.
2. **One triage call per turn** (intent + entities + routing) instead of separate intent,
   planner and router calls. A planner is added only for cross-domain requests (Phase 10).
3. **Action proposals gate every side effect.** A proposal freezes the exact parameters
   (hash), has an expiry and idempotency key, and is confirmed by an atomic
   compare-and-set. Execution uses the stored parameters, never regenerated LLM output.
4. **Three outcomes for execution:** confirmed, failed, `pending_verification` (unknown
   after timeout → reconcile with the provider, never blind-retry writes).
5. **One owner per kind of state:** LangGraph `PostgresSaver` = working state;
   `agent_tasks` = queryable projection; `messages` = UI history; Redis = cache, rate
   limits, per-conversation locks only.
6. **Tool registry lives in code** (Pydantic schemas). No DB table for tool definitions.
7. **Vertical domain modules** (`app/domains/<name>/`) register a `DomainSpec`; adding a
   domain does not touch the orchestrator.
8. **Typed message blocks** (data cards, options, slot pickers, confirmation cards) are the
   backend→frontend contract; numbers in data cards come straight from validated tool data.
9. **Celery deferred.** If background jobs are needed (reconciliation, reminders), use ARQ
   (async, Redis-based).

## Additions after approval

- **No-database mode** (user request, Phase 6): when PostgreSQL is unreachable the
  backend still starts, DB endpoints return 503 `database_unavailable`, and the browser
  falls back to `POST /chat/stateless` (client-held history, read-only tools, no actions).

## Roadmap

| # | Phase | Milestone |
|---|---|---|
| 0 | Provider & geography decisions, API accounts (parallel, non-code) | |
| 1 | Foundation (backend + frontend shell + CI) | ✅ |
| 2 | LLM gateway (Gemini + Anthropic + OpenAI, roles, fallback) + streaming chat | ✅ |
| 3 | LangGraph + PostgresSaver, triage, domain registry, honest capability gaps | ✅ base |
| 4 | Tool framework (registry, executor, side-effect levels, logging, mocks) | ✅ |
| 5 | Real-time information domain (weather, FX, news) | M1 ✅ |
| 6 | Task engine & human-in-the-loop (proposals, idempotency, verification, audit) | ✅ (reconciliation jobs arrive with real providers) |
| 7 | Restaurant domain with a real reservation provider | M2 = MVP — search + booking workflow ✅; real reservation provider pending (needs a partner account) |
| 8 | MVP hardening (evals, injection tests, tracing, E2E, deploy images) | ✅ all done; also added web search + clinic finder |
| 9 | Healthcare (gated on provider + compliance) | |
| 10 | Hotels/travel, cross-domain planner, user OAuth connections | |
| 11 | Production readiness | |

## Open decisions

- Target geography (India vs US) — determines realistic providers.
- Restaurant booking provider strategy (partner API / self-serve scheduler / onboarded venues).
- Deployment target.

## Changes after approval (2026-12-11)

- **No login.** Anonymous guest sessions (httpOnly cookie) replace email/password auth.
  Rate limits per guest and per IP protect LLM cost. Contact details will be collected
  only when a booking needs them (Phase 6+).
- **Gemini added** as a third provider (primary when configured).
