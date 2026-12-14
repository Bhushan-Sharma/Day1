# WeatherWise – AI Activity Planner

A terminal chat app that tells you the best time for outdoor activities.
You ask in plain English, Claude picks the right weather tool, and the answer is built from
real [Open-Meteo](https://open-meteo.com/) forecast data.

```
You > Find the best time for cycling tomorrow in Pune.

WeatherWise >
Searching location...
Fetching hourly weather forecast...
Analyzing suitable activity windows...

BEST RECOMMENDATION
Location: Pune, Maharashtra, India
Activity: Cycling (2 hours)
Date: Saturday, 2026-12-12 (tomorrow)

 1 7:00 AM - 9:00 AM
   Temp 19.8°C (feels like 21.1°C) | Rain 0% | Wind up to 2.7 km/h
   UV up to 0.9 | Score 100/100, Excellent
   Why: Comfortable temperature, clear sky, calm wind and low UV.
 ...
Weather source: Open-Meteo
```

## What it does

- Finds the 3 best time windows for an activity (walking, running, cycling, picnic, gardening,
  outdoor photography).
- Answers forecast questions ("What is the weather in Panvel tomorrow?").
- Compares days ("Compare tomorrow with Saturday for running").
- Remembers the conversation, so follow-ups like "and what about the evening?" work.
- Asks you when something is missing (no city) or unclear (five different Springfields).

## Requirements

- Python 3.11 or newer
- Internet access
- A Claude login **or** an Anthropic API key (see [Authentication](#authentication))

No weather API key is needed. Open-Meteo is free for non-commercial use.

## Installation

### Windows (PowerShell)

```powershell
cd "path\to\Ai Agent"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks the activate script, run this once and try again:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### Linux / macOS

```bash
cd path/to/ai-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The `claude-agent-sdk` package includes the Claude Code program it needs. You do not have to
install Node.js or anything else.

## Authentication

The app talks to Claude through the Claude Agent SDK. Pick **one** option:

**Option 1 – API key** (recommended for apps)

Get a key from <https://console.anthropic.com/> and set it as an environment variable.

```powershell
# Windows PowerShell (current window only)
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

```bash
# Linux / macOS
export ANTHROPIC_API_KEY="sk-ant-..."
```

Or copy `.env.example` to `.env` and put the key there. `.env` is ignored by git, so the key
never ends up in the repository.

**Option 2 – Existing Claude Code login**

If you already use Claude Code on this computer and are logged in, the app uses that login
automatically. Nothing to set up.

## Run

```powershell
python main.py
```

| Command  | What it does                             |
|----------|------------------------------------------|
| `/help`  | Show commands and example questions      |
| `/reset` | Forget the conversation and start again  |
| `/exit`  | Quit                                     |

Example questions:

- Find the best time to go cycling tomorrow in Pune.
- Is today evening suitable for a walk in Nagpur?
- Find the best 2-hour window for a picnic tomorrow in Panvel.
- Compare tomorrow's weather with Saturday for running in Mumbai.
- Should I go outside now or wait until 6 PM? (it will ask for your city)

## Run the tests

```powershell
python -m pytest
```

The tests use mocked API responses, so they need no internet and no Claude login.

## Configuration

All settings are optional environment variables (or lines in `.env`).

| Variable                   | Default           | Meaning                                    |
|----------------------------|-------------------|--------------------------------------------|
| `ANTHROPIC_API_KEY`        | –                 | Claude API key (not needed if logged in)   |
| `WEATHERWISE_MODEL`        | account default   | Claude model, e.g. `claude-sonnet-5-5`     |
| `WEATHERWISE_HTTP_TIMEOUT` | `10`              | Seconds to wait for Open-Meteo             |
| `WEATHERWISE_CACHE_TTL`    | `600`             | Seconds a forecast is reused               |
| `WEATHERWISE_LOG_LEVEL`    | `INFO`            | Log detail                                 |
| `WEATHERWISE_LOG_FILE`     | `weatherwise.log` | Where logs go (kept off the chat screen)   |

Activity rules (comfortable temperature, wind limits, weights...) live in
`ACTIVITY_PROFILES` in [config.py](config.py). Change the numbers there, or add a new activity
by adding one more entry.

## How it works

```
You  ->  main.py (Rich console)
          ->  agent.py (ClaudeSDKClient, keeps the conversation)
                ->  Claude decides which tool to call
                      ->  weatherwise/tools.py   (2 MCP tools)
                            ->  weatherwise/open_meteo.py  (geocoding + forecast, async HTTPX)
                            ->  weatherwise/scoring.py     (deterministic scores)
```

| File                        | Job                                                          |
|-----------------------------|--------------------------------------------------------------|
| `main.py`                   | Console UI, commands, input loop                             |
| `agent.py`                  | Claude options, system prompt, message handling              |
| `config.py`                 | Settings and activity scoring rules                          |
| `weatherwise/open_meteo.py` | Open-Meteo client: timeouts, error handling, small cache     |
| `weatherwise/scoring.py`    | Scoring algorithm (pure Python, no network, no AI)           |
| `weatherwise/tools.py`      | `get_weather_forecast` and `recommend_activity_windows`      |
| `weatherwise/dates.py`      | Turns "tomorrow" / "saturday" into a date in the city's timezone |
| `weatherwise/models.py`     | Data classes                                                 |
| `tests/`                    | Unit tests with mocked API responses                         |

### The two tools

| Tool                         | Inputs                                                                 |
|------------------------------|------------------------------------------------------------------------|
| `get_weather_forecast`       | `city`, `date`                                                         |
| `recommend_activity_windows` | `city`, `activity`, `date`, `duration_hours`, optional `start_hour`, `end_hour` |

`date` can be `today`, `tomorrow`, a weekday name or `YYYY-MM-DD` (up to 16 days ahead, the
Open-Meteo limit). Dates are worked out in the city's own timezone (`timezone=auto`).

### How scores are calculated

Scores come from Python code, not from Claude.

1. Each hour starts at **100 points**.
2. It loses points for: feels-like temperature outside the comfortable range, rain chance,
   wind, UV index, bad sky conditions (fog, rain, thunderstorm...) and darkness.
3. How many points each thing can cost depends on the activity. Example: wind can cost
   cycling 40 points but walking only 15.
4. A window score = 70% average of its hours + 30% its worst hour.
5. The best three non-overlapping windows are returned, each with the reasons and the points lost.

Ratings: 80+ Excellent, 60+ Good, 40+ Fair, below 40 Poor.

If Open-Meteo does not provide a value, that factor is skipped and reported as missing. It is
never guessed.

> **Note:** Scores are app heuristics based on forecasts. They are not certified safety
> assessments. Use your own judgement in extreme weather.

## Security and privacy

- The agent can use **only** the two weather tools. Built-in file, shell and web tools are
  turned off (`tools=[]`), and other MCP servers and local Claude settings are ignored.
- No database. Nothing about you is stored. The log file holds tool calls (city, date,
  activity) for debugging and stays on your machine.
- No secrets in code. The only secret (optional API key) comes from the environment.

## Troubleshooting

| Problem                                        | Fix                                                          |
|------------------------------------------------|--------------------------------------------------------------|
| "Could not start the AI agent" / login errors  | Set `ANTHROPIC_API_KEY`, or log in to Claude Code            |
| "Could not reach the weather service"          | Check internet / proxy / firewall for `open-meteo.com`       |
| "Several places match ..."                     | Add the region or country: `Springfield, Illinois`           |
| Strange characters instead of `°C`             | Use Windows Terminal, or run `chcp 65001` first              |
| Need more detail                               | Set `WEATHERWISE_LOG_LEVEL=DEBUG` and read `weatherwise.log` |

## Attribution

Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
