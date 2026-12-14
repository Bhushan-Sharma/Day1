"""WeatherWise - AI Activity Planner. Run with: python main.py"""

from __future__ import annotations

import asyncio
import logging
import sys

from claude_agent_sdk import ClaudeSDKError, CLINotFoundError
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.text import Text

import config
from agent import WeatherWiseAgent
from weatherwise.tools import close_client

console = Console()
logger = logging.getLogger("weatherwise.main")

HELP_TEXT = """[bold]Commands[/bold]
  /help   Show this help
  /reset  Forget the conversation and start again
  /exit   Quit

[bold]Try asking[/bold]
  - Find the best time for cycling tomorrow in Pune.
  - Is today evening suitable for a walk in Nagpur?
  - Find the best 2-hour window for a picnic tomorrow in Panvel.
  - Compare tomorrow with Saturday for running in Mumbai.
  - What is the weather forecast for Panvel tomorrow?

[bold]Activities[/bold]
  Walking, running, cycling, picnic, gardening, outdoor photography

[dim]Scores are app heuristics, not certified safety assessments.[/dim]"""


def setup_logging() -> None:
    """Log to a file so the chat screen stays clean."""
    logging.basicConfig(
        filename=config.LOG_FILE,
        level=getattr(logging, config.LOG_LEVEL, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def show_banner() -> None:
    title = Text("WEATHERWISE\nAI ACTIVITY PLANNER", justify="center", style="bold cyan")
    console.print(Panel(title, border_style="cyan", padding=(1, 4)))
    console.print("Hello! I can help you plan outdoor activities.\n")
    console.print("Examples:")
    console.print("  - Find the best time for cycling tomorrow in Pune.")
    console.print("  - Is tonight suitable for a walk in Nagpur?")
    console.print("  - Find a good picnic window tomorrow in Panvel.\n")
    console.print("Type [bold]/help[/bold] for commands.")
    console.print("Type [bold]/exit[/bold] to quit.")
    console.print(f"[dim]{config.ATTRIBUTION}[/dim]\n")


async def answer(agent: WeatherWiseAgent, question: str) -> None:
    console.print("\n[bold green]WeatherWise >[/bold green]")
    seen_status: set[str] = set()
    async for event in agent.ask(question):
        if event.kind == "status":
            if event.text not in seen_status:  # don't repeat lines when two tools run
                seen_status.add(event.text)
                console.print(f"[dim]{event.text}[/dim]")
        elif event.kind == "text":
            console.print()
            # Two trailing spaces = Markdown hard line break, so each line stays on its own row.
            console.print(Markdown(event.text.replace("\n", "  \n")))
        elif event.kind == "error":
            console.print(f"[red]Sorry, something went wrong: {event.text}[/red]")
    console.print()
    console.print(Rule(style="cyan"))


async def run() -> int:
    setup_logging()
    show_banner()

    agent = WeatherWiseAgent()
    try:
        with console.status("Starting the AI agent..."):
            await agent.start()
    except CLINotFoundError:
        console.print("[red]Claude Code CLI was not found. Reinstall with: pip install -U claude-agent-sdk[/red]")
        return 1
    except ClaudeSDKError as exc:
        logger.exception("Could not start agent")
        console.print(f"[red]Could not start the AI agent: {exc}[/red]")
        console.print("Check your login or ANTHROPIC_API_KEY (see README, 'Authentication').")
        return 1

    try:
        while True:
            try:
                raw = await asyncio.to_thread(console.input, "[bold yellow]You >[/bold yellow] ")
            except (EOFError, KeyboardInterrupt):
                break
            question = raw.strip()
            if not question:
                continue

            command = question.lower()
            if command in ("/exit", "/quit", "exit", "quit"):
                break
            if command == "/help":
                console.print(Panel(HELP_TEXT, title="Help", border_style="cyan"))
                continue
            if command == "/reset":
                with console.status("Starting a new conversation..."):
                    await agent.reset()
                console.print("[green]Conversation cleared.[/green]\n")
                continue
            if command.startswith("/"):
                console.print("[red]Unknown command.[/red] Type /help to see the commands.\n")
                continue
            if len(question) > 2000:
                console.print("[red]That message is too long. Please keep it under 2000 characters.[/red]\n")
                continue

            try:
                await answer(agent, question)
            except ClaudeSDKError as exc:
                logger.exception("Agent error")
                console.print(f"[red]The AI agent hit a problem: {exc}[/red]")
                console.print("Type /reset to start a new conversation, or try again.\n")
    finally:
        await agent.stop()
        await close_client()

    console.print("\nGoodbye! Enjoy your time outdoors.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles: show °C correctly
    try:
        sys.exit(asyncio.run(run()))
    except KeyboardInterrupt:
        sys.exit(0)
