from __future__ import annotations

from dotenv import load_dotenv

from .agent import build_agent


def main() -> None:
    load_dotenv()
    agent = build_agent()
    print("Booking agent ready. Try: 'table for 4 tomorrow evening, Italian'. Type 'quit' to exit.\n")
    while True:
        try:
            msg = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if msg.lower() in {"quit", "exit"}:
            break
        if msg:
            print("\nAgent:", end=" ")
            agent(msg)
            print("\n")


if __name__ == "__main__":
    main()
