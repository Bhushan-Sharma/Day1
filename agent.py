"""Chat with the agent from your terminal.

Each run starts a new session (a fresh sandbox). Type a task, watch the agent
think, call tools and answer. Type 'exit' to quit.
"""

import json
import sys
from pathlib import Path

import anthropic

CONFIG_FILE = Path(__file__).with_name("agent_config.json")


def ask_approval(event) -> str:
    """The agent wants to run a tool that needs your OK."""
    print(f"\n[approval needed] {event.name}: {json.dumps(event.input)[:300]}")
    answer = input("Allow? [y/N] ").strip().lower()
    return "allow" if answer in ("y", "yes") else "deny"


def run_turn(client: anthropic.Anthropic, session_id: str, text: str) -> None:
    """Send one message and print the agent's work until it finishes the turn."""
    # Open the stream first so no event is missed, then send the message.
    with client.beta.sessions.events.stream(session_id=session_id) as stream:
        client.beta.sessions.events.send(
            session_id=session_id,
            events=[{"type": "user.message", "content": [{"type": "text", "text": text}]}],
        )
        for event in stream:
            if event.type == "agent.message":
                for block in event.content:
                    if block.type == "text":
                        print(block.text, end="", flush=True)

            elif event.type in ("agent.tool_use", "agent.mcp_tool_use"):
                print(f"\n  -> tool: {event.name} {json.dumps(event.input)[:200]}")
                if event.evaluated_permission == "ask":
                    client.beta.sessions.events.send(
                        session_id=session_id,
                        events=[{
                            "type": "user.tool_confirmation",
                            "tool_use_id": event.id,
                            "result": ask_approval(event),
                        }],
                    )

            elif event.type == "session.status_idle":
                # requires_action = waiting on us (handled above); keep reading.
                if event.stop_reason.type != "requires_action":
                    print()
                    return

            elif event.type == "session.status_terminated":
                print("\n[session ended]")
                sys.exit(0)

            elif event.type == "session.error":
                print(f"\n[error] {event}")


def main() -> None:
    if not CONFIG_FILE.exists():
        sys.exit("No agent_config.json - run `python setup_agent.py` first.")
    config = json.loads(CONFIG_FILE.read_text())

    client = anthropic.Anthropic()
    session = client.beta.sessions.create(
        agent=config["agent_id"],  # latest version of the agent
        environment_id=config["environment_id"],
        async_tools={"type": "enabled"},
        title="Day1 terminal chat",
    )
    print(f"Session {session.id} started. Type a task, or 'exit' to quit.")
    print(f"Trace: https://platform.claude.com/workspaces/default/agents/sessions/{session.id}\n")

    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in ("exit", "quit"):
            break
        if text:
            print("agent> ", end="")
            run_turn(client, session.id, text)


if __name__ == "__main__":
    main()
