"""Open-Meteo client and tool tests. All HTTP calls are mocked - no internet needed."""

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from weatherwise import tools
from weatherwise.open_meteo import (
    AmbiguousLocationError,
    LocationNotFoundError,
    OpenMeteoClient,
    WeatherAPIError,
)

PUNE = {"name": "Pune", "latitude": 18.52, "longitude": 73.86, "country": "India",
        "admin1": "Maharashtra", "timezone": "Asia/Kolkata", "population": 3124458}
OFFSET = 19800  # India, UTC+5:30


def forecast_json(days: int = 3) -> dict:
    start = (datetime.now(timezone.utc) + timedelta(seconds=OFFSET)).replace(
        hour=0, minute=0, second=0, microsecond=0, tzinfo=None
    )
    times = [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(24 * days)]
    n = len(times)
    return {
        "timezone": "Asia/Kolkata",
        "utc_offset_seconds": OFFSET,
        "hourly": {
            "time": times,
            "temperature_2m": [20.0 + (i % 24) / 2 for i in range(n)],
            "apparent_temperature": [20.0 + (i % 24) / 2 for i in range(n)],
            "precipitation_probability": [0] * n,
            "precipitation": [0.0] * n,
            "weather_code": [1] * n,
            "wind_speed_10m": [8.0] * n,
            "uv_index": [None] * n,  # Open-Meteo can omit values; we must not invent them
            "is_day": [1 if 6 <= i % 24 < 18 else 0 for i in range(n)],
        },
    }


def make_client(handler) -> tuple[OpenMeteoClient, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(wrapped))
    return OpenMeteoClient(http=http), calls


def happy(request: httpx.Request) -> httpx.Response:
    if "geocoding" in request.url.host:
        return httpx.Response(200, json={"results": [PUNE]})
    return httpx.Response(200, json=forecast_json())


async def test_geocoding_parses_location():
    client, _ = make_client(happy)
    loc = await client.resolve_location("Pune")
    assert (loc.name, loc.region, loc.country) == ("Pune", "Maharashtra", "India")
    assert loc.label == "Pune, Maharashtra, India"


async def test_location_not_found():
    client, _ = make_client(lambda r: httpx.Response(200, json={"generationtime_ms": 1}))
    with pytest.raises(LocationNotFoundError):
        await client.resolve_location("Zzzzqqq")
    with pytest.raises(LocationNotFoundError):
        await client.resolve_location(" ")


SPRINGFIELDS = [
    {"name": "Springfield", "latitude": 37.2, "longitude": -93.3, "country": "United States",
     "admin1": "Missouri", "population": 166810},
    {"name": "Springfield", "latitude": 42.1, "longitude": -72.6, "country": "United States",
     "admin1": "Massachusetts", "population": 154341},
]


async def test_ambiguous_city_lists_candidates():
    client, _ = make_client(lambda r: httpx.Response(200, json={"results": SPRINGFIELDS}))
    with pytest.raises(AmbiguousLocationError) as info:
        await client.resolve_location("Springfield")
    assert len(info.value.candidates) == 2
    assert "Missouri" in str(info.value)


async def test_region_qualifier_resolves_ambiguity():
    client, _ = make_client(lambda r: httpx.Response(200, json={"results": SPRINGFIELDS}))
    loc = await client.resolve_location("Springfield, Massachusetts")
    assert loc.region == "Massachusetts"


async def test_much_bigger_city_wins():
    small = {**PUNE, "admin1": "Somewhere", "population": 900}
    client, _ = make_client(lambda r: httpx.Response(200, json={"results": [small, PUNE]}))
    assert (await client.resolve_location("Pune")).region == "Maharashtra"


async def test_forecast_parsing_and_request_params():
    client, calls = make_client(happy)
    forecast = await client.get_forecast(await client.resolve_location("Pune"))
    params = calls[-1].url.params
    assert params["timezone"] == "auto"
    assert params["forecast_days"] == "16"
    for name in ("temperature_2m", "apparent_temperature", "precipitation_probability",
                 "precipitation", "weather_code", "wind_speed_10m", "uv_index"):
        assert name in params["hourly"]
    assert len(forecast.hours) == 72
    assert forecast.hours[0].uv_index is None
    assert forecast.hours[12].is_day is True
    assert forecast.timezone == "Asia/Kolkata"


async def test_forecast_is_cached():
    client, calls = make_client(happy)
    loc = await client.resolve_location("Pune")
    await client.get_forecast(loc)
    await client.get_forecast(loc)
    await client.resolve_location("pune")
    assert len(calls) == 2  # one geocoding + one forecast


async def test_timeout_and_network_errors():
    def timeout(request):
        raise httpx.ReadTimeout("slow", request=request)

    def offline(request):
        raise httpx.ConnectError("offline", request=request)

    for handler in (timeout, offline):
        client, _ = make_client(handler)
        with pytest.raises(WeatherAPIError):
            await client.resolve_location("Pune")


async def test_invalid_json_and_api_errors():
    client, _ = make_client(lambda r: httpx.Response(200, text="<html>oops</html>"))
    with pytest.raises(WeatherAPIError):
        await client.resolve_location("Pune")

    client, _ = make_client(lambda r: httpx.Response(400, json={"error": True, "reason": "Bad latitude"}))
    with pytest.raises(WeatherAPIError, match="Bad latitude"):
        await client.resolve_location("Pune")

    def no_hourly(request):
        if "geocoding" in request.url.host:
            return httpx.Response(200, json={"results": [PUNE]})
        return httpx.Response(200, json={"timezone": "Asia/Kolkata"})

    client, _ = make_client(no_hourly)
    with pytest.raises(WeatherAPIError):
        await client.get_forecast(await client.resolve_location("Pune"))


# -- MCP tools ------------------------------------------------------------------
@pytest.fixture
def mocked_tools():
    client, calls = make_client(happy)
    tools.set_client(client)
    yield calls
    tools.set_client(None)


def body(result: dict) -> dict:
    return json.loads(result["content"][0]["text"])


async def test_forecast_tool_returns_real_values(mocked_tools):
    result = await tools.get_weather_forecast.handler({"city": "Pune", "date": "tomorrow"})
    data = body(result)
    assert not result.get("is_error")
    assert data["location"]["name"] == "Pune"
    assert len(data["hourly"]) == 24
    assert data["hourly"][0]["temperature"] == 20.0
    assert data["hourly"][0]["uv_index"] is None
    assert "Open-Meteo" in data["source"]


async def test_recommend_tool_returns_three_scored_windows(mocked_tools):
    result = await tools.recommend_activity_windows.handler(
        {"city": "Pune", "activity": "cycling", "date": "tomorrow", "duration_hours": 2}
    )
    data = body(result)
    assert data["activity"] == "Cycling"
    assert len(data["windows"]) == 3
    assert data["windows"][0]["score"] >= data["windows"][1]["score"] >= data["windows"][2]["score"]
    assert data["windows"][0]["reasons"]
    assert "uv_index" in data["windows"][0]["missing_data"]
    assert "heuristics" in data["disclaimer"]
    assert len(mocked_tools) == 2  # one geocoding + one forecast call


async def test_recommend_tool_time_range(mocked_tools):
    result = await tools.recommend_activity_windows.handler(
        {"city": "Pune", "activity": "walk", "date": "tomorrow", "duration_hours": 1,
         "start_hour": 17, "end_hour": 21}
    )
    starts = [w["start"] for w in body(result)["windows"]]
    assert starts and all(s.endswith("PM") for s in starts)


@pytest.mark.parametrize(
    "args",
    [
        {"city": "Pune", "activity": "skydiving", "date": "tomorrow", "duration_hours": 2},
        {"city": "Pune", "activity": "cycling", "date": "tomorrow", "duration_hours": 0},
        {"city": "Pune", "activity": "cycling", "date": "someday", "duration_hours": 2},
        {"city": "Pune", "activity": "cycling", "date": "2030-01-01", "duration_hours": 2},
        {"city": "", "activity": "cycling", "date": "tomorrow", "duration_hours": 2},
    ],
)
async def test_recommend_tool_rejects_bad_input(mocked_tools, args):
    result = await tools.recommend_activity_windows.handler(args)
    assert result["is_error"] is True
    assert body(result)["message"]


async def test_tool_reports_ambiguous_city():
    client, _ = make_client(lambda r: httpx.Response(200, json={"results": SPRINGFIELDS}))
    tools.set_client(client)
    try:
        result = await tools.get_weather_forecast.handler({"city": "Springfield", "date": "today"})
    finally:
        tools.set_client(None)
    data = body(result)
    assert result["is_error"] is True
    assert data["error"] == "ambiguous_location"
    assert {c["region"] for c in data["candidates"]} == {"Missouri", "Massachusetts"}
