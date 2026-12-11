# Smart Agent

An open-source (MIT) personal AI agent that runs on your own computer. Tell it what you want in plain words, even vaguely, and it works out what you mean before acting:

> **you ›** book me a hotel if the temperature drops below 25
>
> **agent ›** Happy to set that up. Two things decide this:
> 1. *Where* should I watch the temperature? Your home city, or a trip destination like Manali?
> 2. Which dates, how many people, and what budget per night?

Once it has the details, it saves the task with all of them (exact place, dates, guests, budget). A background watcher keeps checking. When the condition comes true, the agent wakes up, finds real hotel options and brings you the booking page, after asking your approval.

It works with **Google Gemini** (has a free tier), **OpenAI** or **Claude**. You only need a key for one of them.

---

## Contents

1. [What you need](#1-what-you-need)
2. [Download the code](#2-download-the-code)
3. [Install](#3-install)
4. [Add your API key](#4-add-your-api-key)
5. [Run it](#5-run-it)
6. [Things to try](#6-things-to-try)
7. [All settings (.env)](#7-all-settings-env)
8. [Troubleshooting](#8-troubleshooting)
9. [How it works](#9-how-it-works)
10. [Limits](#10-limits)

---

## 1. What you need

- **Node.js 20.12 or newer.** Check with `node -v`. Download it from [nodejs.org](https://nodejs.org) (pick the LTS version) if needed.
- **Git**, to download the code. Download it from [git-scm.com](https://git-scm.com).
- **An API key** for one AI provider. Gemini is the easiest place to start because it is free. See [step 4](#4-add-your-api-key).

## 2. Download the code

The agent is on the `ayushnighot` branch:

```bash
git clone -b ayushnighot https://github.com/sdeitech/Day1.git
cd Day1
```

## 3. Install

In the project folder (the one with `package.json`), run:

```bash
npm install
```

This downloads the libraries the agent needs into `node_modules/`. You only do it once.

## 4. Add your API key

Keys go in a file named **`.env`** in the main project folder, next to `package.json`, **not** inside `src/`. Don't put keys in any `.ts` file.

```
Day1/
├── .env            ← your keys go here (you create this file)
├── .env.example    ← template showing every setting
├── package.json
├── README.md
└── src/
```

### Step 4a: create the `.env` file

Create a new empty file named exactly `.env` (with the dot, no `.txt` at the end). In VS Code: right-click the project folder → **New File** → type `.env`.

### Step 4b: paste the lines for your AI

Pick **one** of the options below and paste its lines into `.env`. Then replace the placeholder text with your real key.

**Option A: Google Gemini (free, recommended to start)**

1. Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey), sign in with Google and click **Create API key**.
2. Put this in `.env`:
   ```
   LLM_PROVIDER=gemini
   GEMINI_API_KEY=paste-your-gemini-key-here
   ```
   Gemini keys usually start with `AIza`.

**Option B: OpenAI**

1. Go to [platform.openai.com/api-keys](https://platform.openai.com/api-keys) and create a key.
2. Add credit under **Settings → Billing**. The API needs prepaid credit; a ChatGPT Plus subscription does **not** cover it.
3. Put this in `.env`:
   ```
   LLM_PROVIDER=openai
   OPENAI_API_KEY=paste-your-openai-key-here
   ```
   OpenAI keys start with `sk-`.

**Option C: Claude (Anthropic)**

1. Go to [console.anthropic.com](https://console.anthropic.com), create a key and add credit.
2. Put this in `.env`:
   ```
   LLM_PROVIDER=anthropic
   ANTHROPIC_API_KEY=paste-your-claude-key-here
   ```
   Claude keys start with `sk-ant-`.

### Rules for the `.env` file

- Write it exactly as `NAME=value`: no quotes, no spaces around `=`.
- Save the file (Ctrl+S) after editing.
- You can keep keys for several providers in the same file. `LLM_PROVIDER` decides which one is used. To switch later, change only that line.
- **Never share or commit `.env`.** It is already listed in `.gitignore`, so git won't upload it.

A complete example with all three keys:

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=AIzaSy...your-key...
OPENAI_API_KEY=sk-proj-...your-key...
ANTHROPIC_API_KEY=sk-ant-...your-key...
```

## 5. Run it

Open **two terminals** in the project folder (in VS Code: **Terminal → New Terminal**, then the **+** button for a second one).

**Terminal 1: chat with the agent**

```bash
npm start
```

The first line shows which AI it is using, for example `gemini: gemini-flash-latest`. Type your request after `you ›` and press Enter.

**Terminal 2: the background watcher**

```bash
npm run watcher
```

Leave this running. It checks your "if X then Y" tasks every minute and runs them when the condition comes true. If you close it, watches pause until you start it again.

You only need the watcher for conditional tasks. For normal questions and searches, `npm start` alone is enough.

### Chat commands

Type these at the `you ›` prompt:

| Command | What it does |
|---|---|
| `/help` | Show the commands |
| `/watches` | List your conditional tasks and their status |
| `/memory` | Show what the agent remembers about you |
| `/approvals` | Review actions that waited for your OK while you were away |
| `/new` | Start a fresh conversation (memory is kept) |
| `/exit` | Quit |

### Approvals

Before it does anything on your behalf, such as opening a booking page or creating a watch, the agent asks you to confirm with `y` or `n`. When a watch fires while you aren't chatting, those actions wait in a queue. You'll see them the next time you run `npm start`, or with `/approvals`.

## 6. Things to try

- `what's the weather in Shimla right now?`
- `find 2 well-rated hotels on Mall Road, Shimla`
- `book me a hotel if the temperature drops below 25` *(it asks where, when and the budget)*
- `if it's going to rain tomorrow in Mumbai, remind me to carry an umbrella`
- `my home city is Pune and I usually travel with my wife` *(it remembers this)*

## 7. All settings (.env)

Only the key for your chosen AI is required. Everything else is optional.

| Setting | What it does | Default |
|---|---|---|
| `LLM_PROVIDER` | Which AI to use: `gemini`, `openai` or `anthropic` | The provider whose key is set, if only one is; otherwise `anthropic` |
| `GEMINI_API_KEY` | Your Gemini key | – |
| `GEMINI_MODEL` | Gemini model name | `gemini-flash-latest` |
| `OPENAI_API_KEY` | Your OpenAI key | – |
| `OPENAI_MODEL` | OpenAI model name | `gpt-5.5` |
| `OPENAI_REASONING_EFFORT` | `low`, `medium` or `high`. Set `none-sent` for models that don't reason step by step | `medium` |
| `ANTHROPIC_API_KEY` | Your Claude key | – |
| `ANTHROPIC_MODEL` | Claude model name | `claude-opus-5-5` |
| `NTFY_TOPIC` | Sends notifications to your phone. Install the [ntfy](https://ntfy.sh) app, subscribe to a long random topic name and put that name here | Notifications only in the terminal |
| `WATCHER_TICK_SECONDS` | How often the watcher wakes up to check due watches | `60` |

`.env.example` has all of these with comments.

## 8. Troubleshooting

| You see | What to do |
|---|---|
| `node` or `npm` is not recognized | Install Node.js from [nodejs.org](https://nodejs.org), then close and reopen the terminal. |
| A message saying the API key is missing | `.env` isn't in the main folder, isn't named exactly `.env`, or isn't saved. Check [step 4](#4-add-your-api-key). |
| "Invalid API key" or a 401 / 400 error | The key was copied wrongly. Copy it again, with no quotes or spaces. |
| OpenAI: "out of credit" / `insufficient_quota` | Your OpenAI account has no API credit. Add some under **Settings → Billing** at platform.openai.com. |
| Gemini: free-tier limit reached (429) | Google limits free requests per minute and per day. Wait a minute, or try again tomorrow. |
| Gemini: "high demand" / 503 | Google's servers are busy. The agent retries automatically; if it still fails, try again a bit later. |
| Gemini: "model not found" (404) | Set `GEMINI_MODEL` in `.env` to a model your key can use, e.g. `gemini-flash-latest`. |
| A watch never runs | `npm run watcher` must be running. Check the task with `/watches`. |
| The weather is for the wrong town | Some names exist in several states. Include the state, e.g. "Manali, Himachal Pradesh, India". |

## 9. How it works

```
 you ─► cli.ts ─► agent.ts ─► agent-gemini.ts | agent-openai.ts | agent-claude.ts   (AI + tools loop)
                    │          tools/execute.ts: checks tool input, asks approval for sensitive tools
                    │
                    ├─ ask_user / remember / forget
                    ├─ get_weather (Open-Meteo, free, no key)
                    ├─ web search (Google Search / OpenAI search / Claude search)
                    ├─ create_watch / list_watches / cancel_watch ──► data/watches.json
                    └─ send_notification / open_in_browser
                                                     ▲
 watcher.ts ── every minute: check due watches ──────┘
     condition true? ─► new agent run with "[WATCH TRIGGERED]" + the saved context
                        sensitive actions ─► data/approvals.json (reviewed on next `npm start`)
```

Weather conditions are checked by plain code, so they cost no AI usage until they fire. Free-form conditions ("if the flight price drops below ₹4000") use a short AI + web search check.

Everything the agent stores is plain JSON in the `data/` folder, which is created on first run and never committed. Delete a file there to reset that part.

### Project files

| File | Purpose |
|---|---|
| `src/cli.ts` | The chat screen you type into |
| `src/watcher.ts` | The background checker for conditional tasks |
| `src/agent.ts` | Picks the AI provider from `.env` |
| `src/agent-gemini.ts`, `agent-openai.ts`, `agent-claude.ts` | One file per AI provider |
| `src/prompt.ts` | The instructions that make the agent ask the right questions |
| `src/conditions.ts` | Checks whether a watch's condition is true |
| `src/config.ts` | Reads the `.env` settings |
| `src/store.ts` | Saves memory, watches and approvals in `data/` |
| `src/tools/` | One file per ability (weather, memory, watches, notifications, browser) |

### Adding abilities

Each tool is one small file in `src/tools/`: a name, a description, a zod schema for its input, and a `run` function. Add an `approval` function if it acts on your behalf. Then register it in `src/tools/index.ts`; it works with all three AI providers. Ideas: a hotel or flight booking API, email, Google Calendar, Telegram.

Check your changes compile with:

```bash
npm run typecheck
```

## 10. Limits

- **It does not pay for anything.** It finds the option and opens the booking page or sends you the link; you complete the payment. Fully automatic booking needs a booking-API tool added.
- **Watches only run while `npm run watcher` is running.** To keep it always on, run it on a computer that stays awake, or as a Windows Task Scheduler task.
- **Free Gemini has daily limits.** One request can use several AI calls, because the agent searches and works in steps.
- **Reading a full web page is Claude-only.** With Gemini and OpenAI, the agent relies on search results.

## License

MIT. See [LICENSE](LICENSE).
