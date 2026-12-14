"""CLI chat with the booking agent.

    python main.py --env clinic --user P001
    python main.py --env florist --user C001
    python main.py                      # environment unknown: the agent will ask / infer

Commands inside the chat: /quit, /reset, /env <clinic|florist|unknown>, /state
"""
from __future__ import annotations

import argparse
import json
import logging

import config
from agent import BookingAgent


def main() -> None:
    parser = argparse.ArgumentParser(description="Booking agent CLI")
    parser.add_argument("--env", default="unknown", choices=["clinic", "florist", "unknown"])
    parser.add_argument("--user", default=None, help="Logged-in patient/customer id, e.g. P001 or C001")
    parser.add_argument("--verbose", action="store_true", help="Show agent logs on the console")
    args = parser.parse_args()

    settings = config.get_settings()
    config.setup_logging(settings)
    if not args.verbose:  # keep logs in the file only
        root = logging.getLogger()
        root.handlers = [h for h in root.handlers if isinstance(h, logging.FileHandler)]

    agent = BookingAgent(settings)
    env, user, thread = args.env, args.user, agent.new_thread_id()
    mode = type(agent.detector).__name__
    print(f"Booking agent ready  (environment={env}, user={user or 'guest'}, NLU={mode})")
    print("Type /quit to exit, /reset to start over, /env <name> to switch environment, /state to inspect.\n")

    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text == "/quit":
            break
        if text == "/reset":
            thread = agent.new_thread_id()
            print("(conversation reset)\n")
            continue
        if text.startswith("/env"):
            env = (text.split() + ["unknown"])[1]
            print(f"(environment set to {env})\n")
            continue
        if text == "/state":
            print(json.dumps(agent.get_state(thread), indent=2, default=str)[:4000], "\n")
            continue
        reply = agent.chat(text, thread_id=thread, environment=env, user_id=user)
        print(f"\nagent> {reply.text}\n")


if __name__ == "__main__":
    main()
