# Architecture

## Components

| Component (from the requirements) | Implementation |
|---|---|
| Conversation Manager | `core/conversation.py`: `Session` holds the full message history, turn counter, latest user message, the pending booking, completed bookings and verified patients/customers. `SessionStore` keeps sessions in memory and can be swapped for another store. |
| LLM / Reasoning Engine | `core/agent.py` + `llm/*`. A manual tool-use loop, so the code controls confirmation and approval. Providers sit behind one `LLMProvider` interface: Claude (default), OpenAI, and Scripted for tests. |
| Intent Classifier | `core/intent.py`. A deterministic first pass that adds an *advisory* hint to each turn: the intent, the likely business and an ambiguity flag. Generic words ("booking", "appointment", "order") count only as weak signals. |
| Runtime Context Manager | `core/runtime.py`. `RuntimeContext(environment_type)`: `clinic` and `flourish` are locked; `auto` starts with no business selected. Also provides `Clock` (business timezone). |
| Playbook Manager | `playbooks/__init__.py` loads `domains/<business>/playbook.md`, or `playbooks/router.md` while the business is unknown. |
| Tool Registry | `core/tools.py`. Each tool is tagged with its environment. `tools_for(session)` exposes only the active environment's tools, and `execute()` refuses any other tool even if the LLM asks for it. |
| API Integration Layer | `integrations.py` (`BaseApiClient`, `ApiError`) + `domains/<business>/client.py`. |
| Validation Layer | `validation.py` (shared validators) + `domains/<business>/validation.py` (business rules). The backend stays the final authority. |
| Response Generator | The LLM writes the replies, following `core/prompts.py` and the playbook. User-facing errors for LLM or loop failures come from `agent.py`. |

## One user message, step by step

```
user text
  │
  ▼
Session.turn += 1, last_user_message = text                (Conversation Manager)
IntentClassifier.classify(text, active_env) → hint          (Intent Classifier)
history += user message + <turn_context>                    (date/time, environment, hint, pending booking)
  │
  ▼  loop (max 10 steps)
system = core rules + playbook(active_env)                  (Runtime Context + Playbook Manager)
tools  = registry.specs_for(session)                        (Tool Registry: active environment only)
LLM.complete(system, history, tools)
  ├─ text only → reply to user, done
  └─ tool calls → registry.execute(...) for each
                  ├─ validation (domain rules)
                  ├─ backend API call (mock or real)
                  └─ JSON result {ok, data | error{code,message,retryable}, instruction?}
                  history += tool results → next loop step
```

The `<turn_context>` block goes into each user message instead of the system prompt. History is
therefore append-only, and the system prompt changes only when the environment changes. This matters
for Claude: its thinking blocks must be passed back unchanged, and a stable prefix lets prompt caching
work.

## Safety model: booking happens only after explicit confirmation

These rules are enforced **in code**. The prompt tells the LLM the same rules, but correctness does
not depend on the LLM following them.

1. **Prepare.** `prepare_clinic_appointment` / `prepare_flourish_booking` validate the input, check
   referenced ids against live backend data, check availability *right now*, and store the exact
   backend payload as a `PendingBooking` with a summary. The LLM gets back only a `pending_booking_id`,
   so it cannot change the details after the user has seen them.
2. **Confirm.** `create_*` refuses (`confirmation_required`) unless the user's latest message came in a
   *later turn* than the summary and is an unambiguous yes (`guards.is_explicit_confirmation`). A
   message like "yes but change it to 2pm" is not a yes.
3. **Commit.** The backend call carries an idempotency key derived from the payload. Repeating a
   confirmation returns the existing booking with `duplicate_request: true`. The backend also rejects
   duplicates and overlapping bookings.
4. **Report.** A booking id reaches the user only from a successful create result. If a slot or seats
   disappear between summary and confirmation, the pending booking is dropped, fresh alternatives are
   fetched, and the agent asks the user to choose again.

Other guarantees:
- **No invented data.** Every slot, class, price and id the agent presents comes from a tool result.
  The playbooks forbid quoting anything else, and prices are calculated by the backend.
- **Business isolation.** Tools from the other business are neither shown to the LLM nor executable.
  The registry returns `tool_not_available` if the LLM tries.
- **Failures.** Backend errors map to `backend_unavailable` (marked retryable) or to a specific business
  error code. LLM or provider failures, and runaway loops, produce a polite "nothing was booked" reply.

## Edge cases → where they are handled

| Edge case | Handling |
|---|---|
| Incomplete information | `prepare_*` returns `missing_fields` and `validation_errors`, and the agent asks only for those. The playbooks list what to collect, in order. |
| Requirements change midway | History keeps all known facts. Calling prepare again replaces the pending booking. Only the latest `pending_booking_id` can be committed. |
| Ambiguous instructions | The intent hint flags ambiguity. Name searches that return several matches (`name_query`) carry a "Several … match; ask" note. Router playbook. |
| Nothing available | Tools return an empty result plus a note suggesting other dates, providers or classes. |
| API error | `ApiError` → structured `backend_unavailable` (retryable) result. Fault injection is available for tests. |
| Selected slot unavailable | Checked at prepare *and* at commit (409 from the backend). Either way, fresh alternatives come back. |
| Unsupported request | The playbooks list what is out of scope. In a locked environment, other-business tools don't exist. |
| Cancel before confirmation | `discard_pending_booking`. |
| Business context changes | `select_business_context` (auto mode only) switches the playbook and tools and discards the pending booking. |
| Duplicate requests | Idempotency key, a per-session record of committed bookings, and backend duplicate rules. |

## Adding a third business

1. Create `domains/<new>/` containing `client.py`, `validation.py`, `tools.py` (with `ENV = "<new>"`) and
   `playbook.md`.
2. Add `"<new>"` to `BUSINESS_ENVIRONMENTS` in `core/runtime.py` and register its playbook path in
   `PlaybookManager`.
3. Register its tools and client in `factory.py`, and add keyword cues in `core/intent.py`.

Nothing in `core/` needs to change.

## Adding another LLM or agent framework

Implement `LLMProvider.complete(system, messages, tools) -> LLMResponse` (see `llm/openai_provider.py`,
about 80 lines) and select it in `factory.build_llm`.

The tool registry is framework-neutral: a `Tool` is a name, a JSON schema and an async handler. That
makes it easy to expose the same tools through LangChain/LangGraph, MCP or a hosted agent platform.
The confirmation guards travel with the tools, so they still apply under another framework.
