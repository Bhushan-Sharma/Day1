"""Terminal chat with the booking agent.

    python -m booking_agent.app.cli --env clinic
    python -m booking_agent.app.cli --env flourish --show-tools
    python -m booking_agent.app.cli --env auto
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging

from ..config import Settings
from ..core.runtime import ENVIRONMENT_TYPES
from ..factory import build_container

DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"


async def run(env: str, show_tools: bool) -> None:
    settings = Settings.from_env()
    settings.environment_type = env
    container = build_container(settings)
    session = container.sessions.create(env)
    backends = (
        f"clinic={settings.clinic_api_url or 'mock'}, flourish={settings.flourish_api_url or 'mock'}"
    )
    print(f"{BOLD}Booking agent{RESET}  environment_type={env}  llm={settings.llm_provider}  backends: {backends}")
    print("Type 'quit' to exit, 'state' to show session state.\n")
    try:
        while True:
            try:
                text = input(f"{BOLD}You:{RESET} ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not text:
                continue
            if text.lower() in ("quit", "exit"):
                break
            if text.lower() == "state":
                print(json.dumps(session.snapshot(), indent=2, default=str))
                continue
            reply = await container.agent.handle_message(session, text)
            if show_tools:
                for call in reply.tool_calls:
                    status = "ok" if call["ok"] else "error"
                    print(f"{DIM}  -> {call['name']}({json.dumps(call['arguments'])}) [{status}]{RESET}")
            print(f"{BOLD}Agent:{RESET} {reply.text}\n")
    finally:
        await container.aclose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Chat with the booking agent in the terminal.")
    parser.add_argument("--env", choices=ENVIRONMENT_TYPES, default=None, help="runtime environment_type")
    parser.add_argument("--show-tools", action="store_true", help="print tool calls as they happen")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.WARNING)
    asyncio.run(run(args.env or Settings.from_env().environment_type, args.show_tools))


if __name__ == "__main__":
    main()
