# Booking Agent (agentic, free stack)

A restaurant booking assistant where the **model decides the next step** from a goal and a set of tools, instead of following a scripted slot-filling flow.

- **Framework:** [Strands Agents](https://strandsagents.com) (open source)
- **LLM (free):** Groq or Gemini free tier, or Ollama fully local. Any OpenAI-compatible endpoint works.
- **Data:** SQLite (no setup). Replace `store.py` with a real booking API later.

## What makes it agentic
- Plans from the goal: resolves "tomorrow", searches first, and asks questions only when a missing detail changes the result.
- Recovers on its own: if nothing fits, it widens dates, times and cuisine and offers alternatives.
- Multi-step work: hold slot, check policy, confirm, and handle changes by rebooking and cancelling.
- Escalates to a human for large parties, complaints and anything it cannot resolve.

## Guardrails (enforced in code, not prompts)
| Risk | Control |
|---|---|
| Booking or cancelling without consent | `ApprovalHook` blocks `create_booking` / `cancel_booking` until a human approves |
| Double booking | 10-minute slot holds, a UNIQUE constraint, and idempotent confirm |
| Touching others' bookings | Ownership checks inside the tools |
| Hallucinated availability | Prompt says to use tool facts only; all data comes from tools |

## Run it
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # add a free GROQ_API_KEY or GEMINI_API_KEY
booking-agent               # CLI chat
booking-agent-ui            # Web UI at http://127.0.0.1:8000
```
Fully local alternative: install [Ollama](https://ollama.com), run `ollama pull llama3.1`, and set `LLM_PROVIDER=ollama`.

Example: `table for 4 tomorrow evening, Italian, then cancel my Friday booking`

## Test
```bash
pytest -q
```
Tests cover the store, tool scoping, idempotency, authorization and the approval hook, with no API key needed. CI runs on GitHub Actions.

## Layout
```
src/booking_agent/
  agent.py       model/provider setup + system prompt
  tools.py       tools the agent can call
  guardrails.py  human approval hook
  store.py       SQLite availability and bookings
  cli.py         chat loop
tests/           pytest suite
```

## Next steps
Add evals with `strands-evals` (sold-out, mid-conversation changes, adversarial prompts), swap SQLite for a real API, and deploy behind a web or WhatsApp channel.
