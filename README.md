# Day1
AI Training

## Simple agentic AI

A small agent built on Claude Managed Agents: Anthropic runs the agent loop
and a sandbox container where its tools (bash, file editing) execute. You type
a task; the agent plans, runs commands, checks results and answers.

```bash
sudo apt install python3.10-venv   # if venv/pip are missing
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
ant auth login            # or: export ANTHROPIC_API_KEY=...
python setup_agent.py     # once: creates the agent + environment
python agent.py           # chat with it
```

Try: `Write a Python script that finds the first 20 primes, run it, and show the output.`

- `setup_agent.py` - creates the agent (model, system prompt, tools) once and saves its ID.
- `agent.py` - starts a session, streams the agent's messages and tool calls, asks you to approve risky tool calls.

## Local version: Claude Agent SDK

`agent_sdk_agent.py` is the same idea, but the agent loop runs on your machine
through the Claude Agent SDK and uses your Claude Code login (no API key needed).
It has two custom tools (`calculate`, `current_time`) plus file tools, works inside
`./workspace`, and asks y/N before any shell command.

```bash
python agent_sdk_agent.py                # interactive chat
python agent_sdk_agent.py "your task"    # one task, then exit
```
