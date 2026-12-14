"""Custom MCP tools that Claude can call. These are the ONLY tools the agent gets."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta
from typing import Any

from claude_agent_sdk import create_sdk_mcp_server, tool

import config
from weatherwise.dates import resolve_date
from weatherwise.models import Forecast, HourlyWeather, WindowRecommendation
from weatherwise.open_meteo import AmbiguousLocationError, OpenMeteoClient, WeatherWiseError
from weatherwise.scoring import describe_weather_code, find_best_windows, resolve_activity

logger = logging.getLogger(__name__)

SERVER_NAME = "weather"
TOOL_NAMES = [
    f"mcp__{SERVER_NAME}__get_weather_forecast",
    f"mcp__{SERVER_NAME}__recommend_activity_windows",
]

_client: OpenMeteoClient | None = None


def get_client() -> OpenMeteoClient:
    global _client
    if _client is None:
        _client = OpenMeteoClient()
    return _client


def set_client(client: OpenMeteoClient | None) -> None:
    """Used by tests to inject a mocked client."""
    global _client
    _client = client


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def fmt_time(value: datetime) -> str:
    return value.strftime("%I:%M %p").lstrip("0")


# -- core logic (plain functions, easy to test) -------------------------------
async def _load(city: str, date_text: str) -> tuple[Forecast, date, list[HourlyWeather], datetime]:
    client = get_client()
    location = await client.resolve_location(city)
    forecast = await client.get_forecast(location)
    now = forecast.local_now()
    try:
        day = resolve_date(date_text, now.date())
    except ValueError as exc:
        raise WeatherWiseError(str(exc)) from exc
    hours = forecast.hours_for(day)
    if not hours:
        raise WeatherWiseError(
            f"No forecast for {day.isoformat()}. Open-Meteo covers {forecast.first_date} to "
            f"{forecast.last_date} (up to {config.FORECAST_DAYS} days ahead)."
        )
    return forecast, day, hours, now


def _base_payload(forecast: Forecast, day: date, now: datetime) -> dict[str, Any]:
    loc = forecast.location
    return {
        "location": {
            "name": loc.name, "region": loc.region, "country": loc.country,
            "latitude": loc.latitude, "longitude": loc.longitude,
        },
        "timezone": forecast.timezone,
        "local_time_now": now.strftime("%Y-%m-%d %H:%M"),
        "date": day.isoformat(),
        "weekday": day.strftime("%A"),
        "units": {"temperature": "°C", "wind_speed": "km/h", "precipitation": "mm", "rain_probability": "%"},
        "source": config.ATTRIBUTION,
    }


async def forecast_payload(city: str, date_text: str) -> dict[str, Any]:
    forecast, day, hours, now = await _load(city, date_text)
    payload = _base_payload(forecast, day, now)
    payload["hourly"] = [
        {
            "time": fmt_time(h.time),
            "temperature": h.temperature_c,
            "feels_like": h.apparent_temperature_c,
            "rain_probability": h.precipitation_probability,
            "precipitation": h.precipitation_mm,
            "wind_speed": h.wind_speed_kmh,
            "uv_index": h.uv_index,
            "condition": describe_weather_code(h.weather_code),
            "daylight": h.is_day,
        }
        for h in hours
    ]
    payload["note"] = "null means the value is not available from Open-Meteo. Do not guess it."
    return payload


def _window_dict(rank: int, w: WindowRecommendation) -> dict[str, Any]:
    return {
        "rank": rank,
        "start": fmt_time(w.start),
        "end": fmt_time(w.end),
        "score": w.score,
        "rating": w.rating,
        "avg_temperature": w.avg_temperature_c,
        "avg_feels_like": w.avg_apparent_temperature_c,
        "max_rain_probability": w.max_precipitation_probability,
        "total_precipitation": w.total_precipitation_mm,
        "max_wind_speed": w.max_wind_speed_kmh,
        "max_uv_index": w.max_uv_index,
        "condition": w.condition,
        "reasons": w.reasons,
        "points_lost": w.penalties,
        "missing_data": w.missing_data,
    }


async def recommendation_payload(
    city: str,
    activity: str,
    date_text: str,
    duration_hours: Any,
    start_hour: Any = None,
    end_hour: Any = None,
) -> dict[str, Any]:
    profile = resolve_activity(activity)
    if profile is None:
        supported = ", ".join(p.name for p in config.ACTIVITY_PROFILES.values())
        raise WeatherWiseError(f"'{activity}' is not supported yet. Supported activities: {supported}.")

    try:
        duration = int(duration_hours)
    except (TypeError, ValueError):
        raise WeatherWiseError("duration_hours must be a whole number of hours.") from None
    if not 1 <= duration <= config.MAX_DURATION_HOURS:
        raise WeatherWiseError(f"duration_hours must be between 1 and {config.MAX_DURATION_HOURS}.")

    def hour_limit(value: Any, name: str) -> int | None:
        if value is None:
            return None
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise WeatherWiseError(f"{name} must be a whole hour between 0 and 24.") from None
        if not 0 <= number <= 24:
            raise WeatherWiseError(f"{name} must be between 0 and 24.")
        return number

    first, last = hour_limit(start_hour, "start_hour"), hour_limit(end_hour, "end_hour")
    if first is not None and last is not None and last - first < duration:
        raise WeatherWiseError("The time range is shorter than the requested duration.")

    forecast, day, hours, now = await _load(city, date_text)

    # Never recommend hours that already passed today.
    not_before = None
    if day == now.date():
        not_before = now.replace(minute=0, second=0, microsecond=0)
        if now.minute > 0:
            not_before += timedelta(hours=1)

    windows = find_best_windows(
        hours, profile, duration, not_before=not_before, start_hour=first, end_hour=last
    )
    payload = _base_payload(forecast, day, now)
    payload.update(
        {
            "activity": profile.name,
            "duration_hours": duration,
            "windows": [_window_dict(i, w) for i, w in enumerate(windows, start=1)],
            "disclaimer": config.SCORE_DISCLAIMER,
        }
    )
    if not windows:
        payload["message"] = (
            "No window of that length is left in the requested time range. "
            "Try a shorter duration, a wider time range or another day."
        )
    return payload


# -- MCP wrappers ---------------------------------------------------------------
def _ok(payload: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]}


def _error(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, AmbiguousLocationError):
        body: dict[str, Any] = {
            "error": "ambiguous_location",
            "message": str(exc),
            "candidates": [
                {"name": c.name, "region": c.region, "country": c.country} for c in exc.candidates
            ],
            "hint": "Ask the user which one they mean, then call again with 'City, Region'.",
        }
    elif isinstance(exc, WeatherWiseError):
        body = {"error": type(exc).__name__, "message": str(exc)}
    else:
        logger.exception("Unexpected tool error")
        body = {"error": "internal_error", "message": "Something went wrong inside WeatherWise."}
    return {"content": [{"type": "text", "text": json.dumps(body, ensure_ascii=False)}], "is_error": True}


DATE_HELP = "today, tomorrow, a weekday name (e.g. saturday) or YYYY-MM-DD. Resolved in the city's timezone."

@tool(
    "get_weather_forecast",
    "Get the real hourly weather forecast (Open-Meteo) for a city on one date: temperature, "
    "feels-like, rain probability, precipitation, wind, UV index and sky condition.",
    {
        "type": "object",
        "properties": {
            "city": {"type": "string", "description": "City name, optionally 'City, Region' or 'City, Country'."},
            "date": {"type": "string", "description": DATE_HELP},
        },
        "required": ["city", "date"],
    },
)
async def get_weather_forecast(args: dict[str, Any]) -> dict[str, Any]:
    logger.info("get_weather_forecast %s", args)
    try:
        return _ok(await forecast_payload(args.get("city", ""), args.get("date", "today")))
    except Exception as exc:  # noqa: BLE001 - always return a clean tool error
        return _error(exc)


@tool(
    "recommend_activity_windows",
    "Find the three best time windows for an outdoor activity in a city on one date, using real "
    "Open-Meteo data and a deterministic scoring algorithm. Supported activities: walking, running, "
    "cycling, picnic, gardening, outdoor photography.",
    {
        "type": "object",
        "properties": {
            "city": {"type": "string", "description": "City name, optionally 'City, Region' or 'City, Country'."},
            "activity": {"type": "string", "description": "walking, running, cycling, picnic, gardening or outdoor photography."},
            "date": {"type": "string", "description": DATE_HELP},
            "duration_hours": {"type": "integer", "description": "Length of the activity in whole hours (1-12)."},
            "start_hour": {"type": "integer", "description": "Optional. Earliest hour of day, 0-23 (e.g. 17 for evening)."},
            "end_hour": {"type": "integer", "description": "Optional. Latest end hour of day, 1-24 (e.g. 21)."},
        },
        "required": ["city", "activity", "date", "duration_hours"],
    },
)
async def recommend_activity_windows(args: dict[str, Any]) -> dict[str, Any]:
    logger.info("recommend_activity_windows %s", args)
    try:
        return _ok(
            await recommendation_payload(
                args.get("city", ""),
                args.get("activity", ""),
                args.get("date", "today"),
                args.get("duration_hours", 1),
                args.get("start_hour"),
                args.get("end_hour"),
            )
        )
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


def build_weather_server():
    return create_sdk_mcp_server(
        name=SERVER_NAME, version="1.0.0", tools=[get_weather_forecast, recommend_activity_windows]
    )
