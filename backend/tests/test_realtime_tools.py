"""Weather, exchange-rate and news tools against mocked provider HTTP (no network)."""

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.core.config import Settings, get_settings
from app.llm.types import ToolCall
from app.orchestrator.graph import Triage
from app.tools.base import ToolContext, ToolError
from app.tools.catalog import all_tools
from app.tools.realtime.currency import ExchangeRateInput, ExchangeRateTool, Frankfurter
from app.tools.realtime.news import GNews, NewsInput, NewsTool
from app.tools.realtime.weather import OpenMeteo, WeatherInput, WeatherTool, pick_place
from app.tools.registry import ToolRegistry
from tests.conftest import new_conversation, send

CTX = ToolContext(None, None, "UTC", datetime(2026, 12, 11, 8, 30, tzinfo=UTC))

GEO = {
    "results": [
        {
            "name": "Chandigarh",
            "latitude": 30.73,
            "longitude": 76.78,
            "country_code": "IN",
            "country": "India",
            "admin1": "Chandigarh",
            "population": 970602,
            "timezone": "Asia/Kolkata",
        },
        {
            "name": "Chandigarh",
            "latitude": 23.5,
            "longitude": 91.3,
            "country_code": "IN",
            "country": "India",
            "admin1": "Tripura",
            "population": 5607,
        },
    ]
}
FORECAST = {
    "timezone": "Asia/Kolkata",
    "current": {
        "time": "2026-12-11T14:00",
        "temperature_2m": 18.8,
        "relative_humidity_2m": 74,
        "apparent_temperature": 18.9,
        "precipitation": 0.0,
        "weather_code": 3,
        "wind_speed_10m": 8.4,
        "is_day": 1,
    },
    "daily": {
        "time": ["2026-12-11", "2026-12-12"],
        "weather_code": [81, 2],
        "temperature_2m_max": [19.2, 19.1],
        "temperature_2m_min": [13.6, 10.8],
        "precipitation_probability_max": [96, 45],
    },
}


def client_for(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def weather_handler(seen: list[httpx.Request], geo=GEO, status=200):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if status != 200:
            return httpx.Response(status)
        if request.url.host == "geocoding-api.open-meteo.com":
            return httpx.Response(200, json=geo)
        return httpx.Response(200, json=FORECAST)

    return handler


# ---------- weather ----------


async def test_weather_resolves_place_and_maps_conditions():
    seen: list[httpx.Request] = []
    tool = WeatherTool(OpenMeteo(client_for(weather_handler(seen))))
    out = await tool.run(WeatherInput(location="Chandigarh, India", days=2), CTX)
    assert parse_qs(urlparse(str(seen[0].url)).query)["name"] == ["Chandigarh"]
    forecast_q = parse_qs(urlparse(str(seen[1].url)).query)
    assert forecast_q["latitude"] == ["30.73"] and forecast_q["forecast_days"] == ["2"]
    assert out.location.region == "Chandigarh" and out.location.timezone == "Asia/Kolkata"
    assert out.current.temperature_c == 18.8 and out.current.condition == "Overcast"
    assert [d.condition for d in out.daily] == ["Rain showers", "Partly cloudy"]
    assert out.other_matches == []  # the Tripura village is too small to be a real rival
    assert tool.ui_block(out.model_dump(mode="json"))["type"] == "weather"


def test_ambiguous_places_are_reported_and_region_narrows():
    places = [
        {
            "name": "Springfield",
            "admin1": "Missouri",
            "country": "United States",
            "country_code": "US",
            "population": 170188,
        },
        {
            "name": "Springfield",
            "admin1": "Illinois",
            "country": "United States",
            "country_code": "US",
            "population": 114394,
        },
    ]
    best, others = pick_place(places, None)
    assert best["admin1"] == "Missouri"
    assert others == ["Springfield, Illinois, United States"]
    best, _ = pick_place(places, "illinois")
    assert best["admin1"] == "Illinois"


async def test_weather_unknown_place():
    tool = WeatherTool(OpenMeteo(client_for(weather_handler([], geo={}))))
    with pytest.raises(ToolError) as exc:
        await tool.run(WeatherInput(location="Qwertyville"), CTX)
    assert exc.value.code == "location_not_found"


async def test_weather_provider_outage_is_retryable():
    tool = WeatherTool(OpenMeteo(client_for(weather_handler([], status=503))))
    with pytest.raises(ToolError) as exc:
        await tool.run(WeatherInput(location="Pune"), CTX)
    assert exc.value.retryable and exc.value.code == "provider_unavailable"


async def test_weather_transport_failure_is_retryable():
    def boom(request):
        raise httpx.ConnectError("no route")

    tool = WeatherTool(OpenMeteo(client_for(boom)))
    with pytest.raises(ToolError) as exc:
        await tool.run(WeatherInput(location="Pune"), CTX)
    assert exc.value.retryable and exc.value.code == "provider_unreachable"


# ---------- exchange rates ----------


def fx_handler(seen, payload=None, status=200):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if status != 200:
            return httpx.Response(status, json={"message": "not found"})
        return httpx.Response(
            200,
            json=payload
            or {
                "amount": 1.0,
                "base": "USD",
                "date": "2026-12-10",
                "rates": {"INR": 92.78, "EUR": 0.92123},
            },
        )

    return handler


async def test_exchange_rate_converts_with_exact_decimals():
    seen: list[httpx.Request] = []
    tool = ExchangeRateTool(Frankfurter(client_for(fx_handler(seen))))
    out = await tool.run(
        ExchangeRateInput(base="usd", quotes=["inr", "EUR", "INR"], amount=250), CTX
    )
    assert seen[0].url.path == "/v1/latest"
    assert parse_qs(seen[0].url.query.decode())["symbols"] == ["INR,EUR"]
    assert out.rates == {"INR": 92.78, "EUR": 0.92123} and out.quotes == ["INR", "EUR"]
    assert out.converted == {"INR": 23195.0, "EUR": 230.3075}
    assert out.rate_date == "2026-12-10" and "reference rates" in out.note


async def test_exchange_rate_historical_and_same_currency():
    seen: list[httpx.Request] = []
    tool = ExchangeRateTool(Frankfurter(client_for(fx_handler(seen))))
    out = await tool.run(
        ExchangeRateInput(base="USD", quotes=["USD", "INR"], date="2024-01-15"), CTX
    )
    assert seen[0].url.path == "/v1/2024-01-15"
    assert out.rates["USD"] == 1.0


async def test_exchange_rate_rejects_bad_codes_future_dates_and_unknown_currency():
    with pytest.raises(ValueError):
        ExchangeRateInput(base="Dollars", quotes=["INR"])
    tool = ExchangeRateTool(Frankfurter(client_for(fx_handler([], status=404))))
    with pytest.raises(ToolError) as exc:
        await tool.run(ExchangeRateInput(base="USD", quotes=["XYZ"]), CTX)
    assert exc.value.code == "unsupported_currency"
    with pytest.raises(ToolError) as exc:
        await tool.run(ExchangeRateInput(base="USD", quotes=["INR"], date="2027-01-01"), CTX)
    assert exc.value.code == "invalid_date"


# ---------- news ----------


ARTICLES = {
    "articles": [
        {
            "title": "ISRO launches  satellite",
            "description": "A" * 400,
            "url": "https://example.com/a",
            "publishedAt": "2026-12-11T06:00:00Z",
            "source": {"name": "Example News"},
        },
        {"title": "Bad link", "url": "javascript:alert(1)", "source": {"name": "x"}},
        {"title": "", "url": "https://example.com/empty"},
    ]
}


async def test_news_needs_a_key_to_be_registered():
    assert "search_news" not in {t.name for t in ToolRegistry(all_tools(), Settings()).all()}
    keyed = ToolRegistry(all_tools(), Settings(gnews_api_key="k"))
    assert keyed.get("search_news") is not None


async def test_news_search_sanitises_articles(monkeypatch):
    monkeypatch.setattr(get_settings(), "gnews_api_key", __import__("pydantic").SecretStr("k1"))
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=ARTICLES)

    tool = NewsTool(GNews(client_for(handler)))
    out = await tool.run(NewsInput(query="ISRO", country_code="IN"), CTX)
    q = parse_qs(seen[0].url.query.decode())
    assert seen[0].url.path == "/api/v4/search" and q["q"] == ["ISRO"] and q["country"] == ["in"]
    assert [a.title for a in out.articles] == ["ISRO launches satellite"]
    assert len(out.articles[0].description) == 300 and out.articles[0].source == "Example News"

    await tool.run(NewsInput(category="technology"), CTX)
    assert seen[1].url.path == "/api/v4/top-headlines"
    assert parse_qs(seen[1].url.query.decode())["category"] == ["technology"]


async def test_news_bad_key_is_not_retried(monkeypatch):
    monkeypatch.setattr(get_settings(), "gnews_api_key", __import__("pydantic").SecretStr("bad"))
    tool = NewsTool(GNews(client_for(lambda r: httpx.Response(401))))
    with pytest.raises(ToolError) as exc:
        await tool.run(NewsInput(query="x y"), CTX)
    assert exc.value.code == "provider_rejected" and not exc.value.retryable
    assert "bad" not in exc.value.message


# ---------- through the chat endpoint ----------


async def test_weather_card_is_streamed_and_stored(client, guest, fake, registry, monkeypatch):
    tool = registry.get("get_weather")
    monkeypatch.setattr(tool, "_provider", OpenMeteo(client_for(weather_handler([]))))
    fake.triage = Triage(
        domain="realtime_info",
        intent="get_weather",
        needs_realtime_data=True,
        is_action_request=False,
        confidence=0.9,
    )
    fake.script = [
        [
            ToolCall("w1", "get_weather", {"location": "Chandigarh"}),
            ToolCall("w2", "get_weather", {"location": "Chandigarh"}),
        ],
        "18.8°C and overcast in Chandigarh (Open-Meteo, 2:00 PM).",
    ]
    cid = await new_conversation(client)
    _, events = await send(client, cid, "weather in chandigarh?")

    assert "get_weather" in fake.chat_calls()[0].tool_names
    cards = [d["block"] for e, d in events if e == "block"]
    assert cards[0]["type"] == "weather" and cards[0]["source"] == "Open-Meteo"
    assert cards[0]["current"]["temperature_c"] == 18.8 and cards[0]["is_mock"] is False

    stored = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()[1]["blocks"]
    assert [b["type"] for b in stored] == ["weather", "tool_activity"]  # duplicate dropped
    assert len(stored[1]["items"]) == 2


async def test_failed_tool_produces_no_card(client, guest, fake, registry, monkeypatch):
    tool = registry.get("get_weather")
    monkeypatch.setattr(tool, "_provider", OpenMeteo(client_for(weather_handler([], status=500))))
    fake.script = [[ToolCall("w1", "get_weather", {"location": "Pune"})], "Weather is down."]
    cid = await new_conversation(client)
    _, events = await send(client, cid, "weather in pune")
    assert not [e for e, _ in events if e == "block"]
    result = next(d for e, d in events if e == "tool_result")
    assert result["error_code"] == "provider_unavailable"
    stored = (await client.get(f"/api/v1/conversations/{cid}/messages")).json()[1]["blocks"]
    assert [b["type"] for b in stored] == ["tool_activity"]
