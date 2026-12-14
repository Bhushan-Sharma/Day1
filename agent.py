"""Claude agent setup: a stateful ClaudeSDKClient that can only use the weather tools."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

import config
from weatherwise.tools import SERVER_NAME, TOOL_NAMES, build_weather_server

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = f"""You are WeatherWise, a friendly assistant inside a terminal app that helps people \
plan outdoor activities around the weather.

Rules:
- Weather facts and scores must come ONLY from your tools. Never invent or estimate weather values \
or scores. If a value is null/missing, say it is not available.
- Use recommend_activity_windows when the user wants the best time for an activity, asks if a time is \
suitable, or compares days for an activity (call it once per day). Use get_weather_forecast for general \
forecast questions or "now vs later" questions.
- Pass dates as: today, tomorrow, a weekday name, or YYYY-MM-DD. The tools resolve them in the \
city's own timezone and return the real date and local time.
- If no duration is given, use 1 hour for walking/running, 2 hours for the other activities.
- For "morning/afternoon/evening/night" use start_hour/end_hour (morning 5-12, afternoon 12-17, \
evening 17-21, night 20-24).
- If the city is missing and none was mentioned earlier in the chat, ask a short follow-up question. \
Reuse the city/activity from earlier messages when the user leaves them out.
- If a tool reports an ambiguous location, list the options (city, region, country) and ask which one.
- If a tool reports an error, explain it simply and suggest what to try next.
- Supported activities: walking, running, cycling, picnic, gardening, outdoor photography. For \
anything else, say so and offer the closest supported one or a plain forecast.
- You only do weather and outdoor activity planning. Politely decline other tasks.

Answer style (plain terminal, keep it short):
- For recommendations, start with a line "BEST RECOMMENDATION", then Location, Activity, Date \
(with the real date), then up to three numbered windows. For each: time range, temperature \
(and feels-like), rain probability, wind speed, UV index, score with rating, and a one-line reason \
based on the tool's reasons.
- Scores are app heuristics, not certified safety assessments - mention this briefly once per \
recommendation.
- End every answer that uses weather data with: "Weather source: Open-Meteo".
- Use simple words. No tables wider than 80 characters.
"""

STATUS_BY_TOOL = {
    "get_weather_forecast": ["Searching location...", "Fetching hourly weather forecast..."],
    "recommend_activity_windows": [
        "Searching location...",
        "Fetching hourly weather forecast...",
        "Analyzing suitable activity windows...",
    ],
}


@dataclass
class AgentEvent:
    kind: str  # "status" | "text" | "error"
    text: str


def build_options() -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        mcp_servers={SERVER_NAME: build_weather_server()},
        tools=[],  # no built-in tools: no files, no shell, no web
        allowed_tools=list(TOOL_NAMES),  # only our two weather tools
        strict_mcp_config=True,  # ignore MCP servers from user/project settings
        setting_sources=[],  # ignore local Claude Code settings and CLAUDE.md files
        model=config.CLAUDE_MODEL,
        max_turns=config.MAX_TURNS,
    )


class WeatherWiseAgent:
    """Keeps one conversation open so follow-up questions remember earlier ones."""

    def __init__(self) -> None:
        self._client: ClaudeSDKClient | None = None

    async def start(self) -> None:
        self._client = ClaudeSDKClient(options=build_options())
        await self._client.connect()
        logger.info("Agent connected")

    async def stop(self) -> None:
        if self._client is not None:
            try:
                await self._client.disconnect()
            except Exception:  # noqa: BLE001 - shutting down anyway
                logger.exception("Error while disconnecting")
            self._client = None

    async def reset(self) -> None:
        """Forget the conversation and start a fresh one."""
        await self.stop()
        await self.start()

    async def ask(self, prompt: str) -> AsyncIterator[AgentEvent]:
        if self._client is None:
            raise RuntimeError("Agent is not started")
        await self._client.query(prompt)
        async for message in self._client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, ToolUseBlock):
                        short_name = block.name.split("__")[-1]
                        logger.info("Tool call: %s %s", block.name, block.input)
                        for line in STATUS_BY_TOOL.get(short_name, [f"Using {short_name}..."]):
                            yield AgentEvent("status", line)
                    elif isinstance(block, TextBlock) and block.text.strip():
                        yield AgentEvent("text", block.text)
            elif isinstance(message, ResultMessage):
                logger.info(
                    "Turn done: turns=%s cost=%s error=%s", message.num_turns, message.total_cost_usd, message.is_error
                )
                if message.is_error:
                    yield AgentEvent("error", message.result or f"The request failed ({message.subtype}).")
