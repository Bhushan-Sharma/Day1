"""Every tool the platform ships. Registering a tool = adding it to this list.

Tools whose `required_settings` (API keys) are missing are skipped by the registry."""

from functools import lru_cache

from app.core.config import get_settings
from app.tools.base import AnyTool
from app.tools.builtin.calculator import CalculatorTool
from app.tools.builtin.clock import CurrentTimeTool
from app.tools.health.places import FindHealthcareTool
from app.tools.mock.restaurant import MockBookTableTool
from app.tools.realtime.currency import ExchangeRateTool
from app.tools.realtime.news import NewsTool
from app.tools.realtime.weather import WeatherTool
from app.tools.realtime.web_search import WebSearchTool
from app.tools.realtime.wikipedia import ReadWikipediaTool
from app.tools.registry import ToolRegistry
from app.tools.restaurants.search import SearchRestaurantsTool


def all_tools() -> list[AnyTool]:
    return [
        CurrentTimeTool(),
        CalculatorTool(),
        WeatherTool(),
        ExchangeRateTool(),
        NewsTool(),
        WebSearchTool(),
        ReadWikipediaTool(),
        FindHealthcareTool(),
        SearchRestaurantsTool(),
        # Development only (ENABLE_MOCK_TOOLS=true); the registry drops it otherwise.
        MockBookTableTool(),
    ]


@lru_cache
def get_tool_registry() -> ToolRegistry:
    return ToolRegistry(all_tools(), get_settings())
