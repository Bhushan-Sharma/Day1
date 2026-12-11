"""One-time setup: create the agent and its sandbox environment, save their IDs.

Run this once. agent.py reuses the saved IDs for every chat session.
To change the agent later, update it (client.beta.agents.update) instead of
running this again, or delete agent_config.json first to start over.
"""

import json
from pathlib import Path

import anthropic

CONFIG_FILE = Path(__file__).with_name("agent_config.json")

SYSTEM_PROMPT = """You are a helpful assistant that gets tasks done.
You have a Linux sandbox with bash and file tools. When a task needs it,
plan briefly, use your tools to do the work (write and run code, inspect
results), check that it worked, then give a short final answer."""


def main() -> None:
    if CONFIG_FILE.exists():
        print(f"{CONFIG_FILE.name} already exists - nothing to do.")
        return

    client = anthropic.Anthropic()

    # Where the agent's tools run: an Anthropic-hosted container.
    environment = client.beta.environments.create(
        name="day1-agent-env",
        config={
            "type": "cloud",
            "networking": {"type": "limited", "allow_package_managers": True},
        },
    )

    # The agent itself: model + instructions + tools. Persisted and versioned.
    agent = client.beta.agents.create(
        name="Day1 Simple Agent",
        model="claude-opus-5-5",
        system=SYSTEM_PROMPT,
        tools=[
            {
                # Built-in tools: bash, read/write/edit files, glob, grep, ...
                "type": "agent_toolset_20260401",
                "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
                # Web access off; set enabled=True to let it search/fetch the web.
                "configs": [
                    {"name": "web_fetch", "enabled": False},
                    {"name": "web_search", "enabled": False},
                ],
            },
        ],
    )

    CONFIG_FILE.write_text(
        json.dumps({"agent_id": agent.id, "environment_id": environment.id}, indent=2)
    )
    print(f"Created agent {agent.id} (version {agent.version})")
    print(f"Created environment {environment.id}")
    print(f"Saved to {CONFIG_FILE.name}. Now run: python agent.py")


if __name__ == "__main__":
    main()
