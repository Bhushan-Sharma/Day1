"""Weather tools using Open-Meteo (free, no API key): https://open-meteo.com/"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

from llm import tool_spec

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_CODES = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast",
    45: "fog", 48: "freezing fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
    56: "freezing drizzle", 57: "heavy freezing drizzle", 61: "light rain", 63: "rain",
    65: "heavy rain", 66: "freezing rain", 67: "heavy freezing rain", 71: "light snow",
    73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers",
    82: "violent showers", 85: "snow showers", 86: "heavy snow showers",
    95: "thunderstorm", 96: "thunderstorm with hail", 99: "severe thunderstorm with hail",
}


def _get_json(url: str, params: dict) -> dict:
    full = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full, headers={"User-Agent": "langgraph-weather-agent"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _geocode(city: str) -> dict:
    data = _get_json(GEOCODE_URL, {"name": city, "count": 1, "language": "en", "format": "json"})
    results = data.get("results") or []
    if not results:
        raise ValueError(f"Could not find a place named '{city}'. Try adding the state or country.")
    return results[0]


def get_weather(city: str, days: int = 3) -> str:
    days = max(1, min(int(days), 7))
    place = _geocode(city)
    data = _get_json(FORECAST_URL, {
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,"
                   "weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max,precipitation_sum",
        "timezone": "auto",
        "forecast_days": days,
    })
    where = ", ".join(x for x in (place.get("name"), place.get("admin1"), place.get("country")) if x)
    cur = data["current"]
    lines = [
        f"Location: {where} (lat {place['latitude']}, lon {place['longitude']}), timezone {data.get('timezone')}",
        f"Current ({cur['time']}): {WEATHER_CODES.get(cur['weather_code'], 'unknown')}, "
        f"{cur['temperature_2m']}°C (feels like {cur['apparent_temperature']}°C), "
        f"humidity {cur['relative_humidity_2m']}%, wind {cur['wind_speed_10m']} km/h, "
        f"precipitation {cur['precipitation']} mm",
        "Forecast:",
    ]
    d = data["daily"]
    for i, day in enumerate(d["time"]):
        lines.append(
            f"- {day}: {WEATHER_CODES.get(d['weather_code'][i], 'unknown')}, "
            f"{d['temperature_2m_min'][i]}–{d['temperature_2m_max'][i]}°C, "
            f"rain chance {d['precipitation_probability_max'][i]}%, rain {d['precipitation_sum'][i]} mm"
        )
    return "\n".join(lines)


TOOL_FUNCS = {"get_weather": get_weather}

TOOL_SPECS = [
    tool_spec(
        "get_weather",
        "Get current weather and a daily forecast (up to 7 days) for a city.",
        {"city": {"type": "string", "description": "City name, optionally with state/country, e.g. 'Pune, India'"},
         "days": {"type": "integer", "description": "Forecast days, 1-7 (default 3)"}},
        ["city"],
    ),
]

SYSTEM_PROMPT = (
    "You are a weather assistant. Use get_weather for any weather question; never guess weather "
    "from memory. If the user doesn't name a city, ask which city. Give a short, friendly answer "
    "with the key numbers (temperature, rain chance, wind) and practical advice when useful "
    "(umbrella, sunscreen, etc.)."
)
