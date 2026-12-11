# Smart Agent

An open-source (MIT) personal AI agent you run on your own computer. Tell it what you want in plain words, even vaguely, and it works out what you mean:

> **you ›** book me a hotel if the temperature drops below 25
>
> **agent ›** Happy to set that up. Two things decide this:
> 1. *Where* should I watch the temperature? You're in Pune, where it's 31°C now. Or did you mean a trip destination (e.g. Manali is 14°C and already below 25)?
> 2. Dates and budget? Last time you said around ₹4,000/night for 2 people. Same again?

Once it has what it needs, it saves everything with the task (exact place, hotel or how to pick one, dates, guests, budget). A background watcher keeps checking. When the condition comes true, the agent wakes up, researches real options, and brings you the booking page with your approval.

## What makes it "smart"

| Ability | How |
|---|---|
| **Understands vague requests** | Before acting, it works out which details the task depends on (where, when, how many, budget, which option). |
| **Fills gaps itself first** | Uses saved memory about you, the conversation, web search and live weather before asking you anything. |
| **Asks only what matters** | One focused question at a time, with options and a suggested default. |
| **Remembers you** | Saves lasting preferences (home city, budget, hotel taste) in `data/memory.json`, so it doesn't ask twice. |
| **"If X then Y" tasks** | `create_watch` stores the condition, the action and the full agreed context. |
| **Cheap background checks** | Weather conditions are checked by plain code (free Open-Meteo API), with no AI tokens used until they fire. Free-form conditions ("if the flight price drops below ₹4000") use a small AI + web search check. |
| **Research** | The AI provider's built-in web search (plus page fetching on Claude). |
| **Safe** | Anything that acts for you (opening a booking page, creating a watch) asks first. When you're away, actions wait in an approval queue. It never pays for anything itself. |

## Setup

Needs **Node.js 20.12+**.

```bash
npm install
```

Copy `.env.example` to `.env` and choose your AI. Either works, with the same tools, memory and watches:

| AI | What to put in `.env` |
|---|---|
| **Gemini** (free tier) | `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=...` from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) (model: `GEMINI_MODEL`, default `gemini-flash-latest`) |
| **OpenAI** | `LLM_PROVIDER=openai` and `OPENAI_API_KEY=sk-...` (model: `OPENAI_MODEL`, default `gpt-5.5`) |
| **Claude** | `ANTHROPIC_API_KEY=sk-ant-...`, or run `ant auth login` instead of a key (model: `ANTHROPIC_MODEL`, default `claude-opus-5-5`) |

Optional: phone notifications via [ntfy](https://ntfy.sh). Install the app, subscribe to a long random topic, and set `NTFY_TOPIC` in `.env`.

## Use

Two processes. Run each in its own terminal:

```bash
npm start          # chat with the agent
npm run watcher    # keeps checking your conditional tasks (leave it running)
```

Chat commands: `/watches`, `/memory`, `/approvals`, `/new`, `/exit`.

Examples to try:

- `if it's going to rain tomorrow in Mumbai, remind me to carry an umbrella`
- `book me a hotel in Shimla if the temperature drops below 10`
- `find me a cheap hotel near Baga beach for this weekend`
- `my home city is Pune and I usually travel with my wife`  *(it remembers)*

## How it works

```
 you ─► cli.ts ─► agent.ts ─► agent-claude.ts | agent-openai.ts | agent-gemini.ts  (AI + tools loop)
                    │          tools/execute.ts: validates input, asks approval for sensitive tools
                    │
                    ├─ ask_user / remember / forget
                    ├─ get_weather (Open-Meteo)
                    ├─ web search (provider-hosted)
                    ├─ create_watch / list_watches / cancel_watch ──► data/watches.json
                    └─ send_notification / open_in_browser
                                                     ▲
 watcher.ts ── every minute: check due watches ──────┘
     condition true? ─► new Agent run with "[WATCH TRIGGERED] + saved context"
                        sensitive actions ─► data/approvals.json (review on next `npm start`)
```

Everything it knows is in plain JSON under `data/`. You can read or edit it by hand.

## Adding abilities

Each tool is one small file in `src/tools/`: a name, a description, a zod schema and a `run` function. Add an `approval` function if it does something on your behalf. Then register it in `src/tools/index.ts`. Ideas: a real hotel/flight API (Amadeus, Booking.com affiliate), email, Google Calendar, Telegram, smart-home control.

## Limits (honest)

- It does **not** complete payments. It finds the option, fills in dates and guests where the site allows, and opens the page or sends the link. You click "pay". Real booking needs a booking-API tool plugged in (see above).
- Watches run only while `npm run watcher` is running. To keep it always on, run it on a machine that stays awake (or as a Windows Task Scheduler / systemd service).
- Place names can be ambiguous (there are several Manalis). The agent asks for, or adds, the state, and shows which place it resolved.

## Models

- **Gemini:** function calling plus Google Search (as a `web_search` tool). Default `gemini-flash-latest`, which always points at Google's current Flash model.
- **OpenAI:** Responses API with function calling and hosted web search. Default `gpt-5.5`; set `OPENAI_MODEL` for another.
- **Claude:** `claude-opus-5-5` with adaptive thinking and page fetching. If Claude's safety filter declines a request, the API automatically retries it on a fallback model.

## License

MIT. See [LICENSE](LICENSE).
