# AI Project Understanding Agent (.NET)

An agentic AI that explores any codebase on its own and explains it: what the project does, its tech stack, architecture, entry points and key modules. It can also write a full onboarding report.

## How it works

```
 You: "How does authentication work?"
            │
            ▼
 ┌────────────────────┐   tool call    ┌──────────────────────────┐
 │  LLM (OpenRouter)  │ ─────────────► │  Tools (C#)              │
 │  decides next step │ ◄───────────── │  get_project_tree        │
 └────────────────────┘  tool result   │  get_project_stats       │
            │   (loop until done)      │  find_files / read_file  │
            ▼                          │  search_code             │
     Final answer with                 │  write_report            │
     file:line citations               └──────────────────────────┘
```

1. **Think**: the LLM gets your question, the chat history and the list of tools.
2. **Act**: it asks for a tool, for example `read_file("Program.cs")`.
3. **Observe**: the C# code runs the tool and sends the result back.
4. Steps 1–3 repeat, up to 25 steps, until the model gives a final answer.

## Project layout

| File | Purpose |
|---|---|
| `Program.cs` | Configuration, tool wiring, chat loop |
| `Agent/AgentRunner.cs` | The agent loop (think, act, observe) and memory |
| `Agent/Prompts.cs` | System prompt and the `/overview` task |
| `Llm/OpenRouterClient.cs` | Calls OpenRouter's OpenAI-compatible API with tools, retrying on 429 and 5xx errors |
| `Tools/ProjectTools.cs` | The tools the agent can use |
| `Tools/ProjectContext.cs` | Sandboxing (no reads outside the project) and ignored folders |

## Safety

- Read-only access to the target project. Paths outside the root are blocked.
- `bin`, `obj`, `.git`, `node_modules` and binary files are ignored.
- Reports go to the agent's own `reports/` folder, never into the analysed project.
- Each question is capped at 25 steps, and tool output is truncated so it stays within the model's context limit.

## Run it

**Using OpenAI (paid).** In cmd:

```
set OPENAI_API_KEY=sk-proj-...
rem optional, default is gpt-4.1-mini
set OPENAI_MODEL=gpt-4.1-mini
dotnet run --project ProjectUnderstandingAgent -- "D:\Projects\SomeProject"
```

If `OPENAI_API_KEY` is set, the agent uses OpenAI. Otherwise it uses OpenRouter, as shown below.

**Using OpenRouter (free models):**

1. Get a free API key at https://openrouter.ai/keys.
2. In PowerShell:

```powershell
$env:OPENROUTER_API_KEY = "sk-or-..."
# optional: pick another free model that supports tool calling
# default: nvidia/nemotron-3-ultra-550b-a55b:free
# $env:OPENROUTER_MODEL = "google/gemma-4-31b-it:free"
dotnet run --project ProjectUnderstandingAgent -- "D:\Projects\SomeProject"
```

3. Ask questions, or type `/overview` to generate `reports/PROJECT_OVERVIEW.md`.

Free models change often. Look for ones with **Tools** support and a price of $0 at https://openrouter.ai/models.
