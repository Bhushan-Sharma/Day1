"""Real tool: current weather and short forecast. Provider: Open-Meteo (no API key).

Two calls: geocoding (place name -> coordinates) then forecast. Units are metric."""

from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import Tool, ToolContext, ToolError
from app.tools.http import ProviderAdapter

# WMO weather interpretation codes (Open-Meteo docs).
WMO_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Freezing drizzle",
    61: "Slight rain",
    63: "Rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Freezing rain",
    71: "Slight snowfall",
    73: "Snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def describe(code: int | None) -> str:
    return WMO_CODES.get(code, "Unknown") if code is not None else "Unknown"


class WeatherInput(BaseModel):
    location: str = Field(
        description="Place name only, e.g. 'Chandigarh', 'Paris', 'Springfield'.",
        min_length=1,
        max_length=100,
    )
    country_code: str | None = Field(
        default=None,
        description="ISO 3166-1 alpha-2 country code to disambiguate, e.g. 'IN', 'US'.",
        pattern=r"^[A-Za-z]{2}$",
    )
    region: str | None = Field(
        default=None,
        description="State/province to disambiguate, e.g. 'Illinois'.",
        max_length=100,
    )
    days: int = Field(
        default=3, ge=1, le=7, description="Days of daily forecast, starting today (1-7)."
    )


class ResolvedLocation(BaseModel):
    name: str
    region: str | None = None
    country: str | None = None
    country_code: str | None = None
    latitude: float
    longitude: float
    timezone: str


class CurrentWeather(BaseModel):
    observed_at: str = Field(description="Local time of the observation (ISO 8601)")
    temperature_c: float
    feels_like_c: float | None = None
    humidity_pct: float | None = None
    precipitation_mm: float | None = None
    wind_kmh: float | None = None
    condition: str
    is_day: bool | None = None


class DailyForecast(BaseModel):
    date: str
    condition: str
    max_c: float | None = None
    min_c: float | None = None
    precipitation_probability_pct: float | None = None


class WeatherOutput(BaseModel):
    location: ResolvedLocation
    current: CurrentWeather
    daily: list[DailyForecast]
    other_matches: list[str] = Field(
        default_factory=list,
        description="Other places with this name; mention them if the choice is uncertain.",
    )
    units: str = "metric (°C, km/h, mm)"


class OpenMeteo(ProviderAdapter):
    name = "Open-Meteo"

    async def geocode(self, name: str, country_code: str | None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"name": name, "count": 10, "language": "en", "format": "json"}
        if country_code:
            params["countryCode"] = country_code.upper()
        data = await self.get_json("https://geocoding-api.open-meteo.com/v1/search", params=params)
        results = data.get("results") if isinstance(data, dict) else None
        return [r for r in results or [] if isinstance(r, dict)]

    async def forecast(self, lat: float, lon: float, days: int) -> dict[str, Any]:
        data = await self.get_json(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,"
                "precipitation,weather_code,wind_speed_10m,is_day",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max",
                "timezone": "auto",
                "forecast_days": days,
            },
        )
        if not isinstance(data, dict):
            raise ToolError("invalid_provider_response", "Open-Meteo returned unexpected data.")
        return data


def _label(place: dict[str, Any]) -> str:
    return ", ".join(p for p in (place.get("name"), place.get("admin1"), place.get("country")) if p)


def pick_place(
    results: list[dict[str, Any]], region: str | None, timezone: str | None = None
) -> tuple[dict[str, Any], list[str]]:
    """Best match plus other plausible places with the same name (for disambiguation).
    Without a region, places in the user's own timezone are preferred (a user in India
    asking about "Sector 22" means India, not a namesake abroad)."""
    if region:
        wanted = region.casefold()
        narrowed = [r for r in results if wanted in str(r.get("admin1", "")).casefold()]
        results = narrowed or results
    elif timezone:
        local = [r for r in results if r.get("timezone") == timezone]
        results = local or results
    best = results[0]
    best_pop = best.get("population") or 0
    others = [
        _label(r)
        for r in results[1:]
        if (r.get("admin1"), r.get("country_code"))
        != (best.get("admin1"), best.get("country_code"))
        and (r.get("population") or 0) >= max(best_pop * 0.2, 10_000)
    ]
    return best, list(dict.fromkeys(others))[:3]


class WeatherTool(Tool[WeatherInput, WeatherOutput]):
    name = "get_weather"
    description = (
        "Get the current weather and a daily forecast (up to 7 days) for a place, from "
        "Open-Meteo. Pass only the place name in `location`; use `country_code`/`region` to "
        "disambiguate. Report the resolved place and observation time in your answer."
    )
    domain = "realtime_info"
    input_model = WeatherInput
    output_model = WeatherOutput
    activity_label = "Checking the weather"
    source = "Open-Meteo"
    timeout_seconds = 12.0
    cache_ttl_seconds = 600

    def __init__(self, provider: OpenMeteo | None = None):
        self._provider = provider

    @property
    def provider(self) -> OpenMeteo:
        if self._provider is None:
            self._provider = OpenMeteo()
        return self._provider

    async def run(self, args: WeatherInput, ctx: ToolContext) -> WeatherOutput:
        # Models sometimes send "City, Country": geocoding wants the bare name.
        name, _, rest = args.location.partition(",")
        region = args.region or (rest.strip() or None)
        results = await self.provider.geocode(name.strip(), args.country_code)
        if not results:
            raise ToolError("location_not_found", f"No place called {args.location!r} was found.")
        place, others = pick_place(results, region, ctx.timezone)
        try:
            lat, lon = float(place["latitude"]), float(place["longitude"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ToolError("invalid_provider_response", "Location has no coordinates.") from exc

        data = await self.provider.forecast(lat, lon, args.days)
        cur = data.get("current") or {}
        daily = data.get("daily") or {}
        if cur.get("temperature_2m") is None:
            raise ToolError("invalid_provider_response", "Open-Meteo returned no current data.")

        def col(key: str) -> list[Any]:
            value = daily.get(key)
            return value if isinstance(value, list) else []

        dates = col("time")
        codes, maxes, mins, pops = (
            col("weather_code"),
            col("temperature_2m_max"),
            col("temperature_2m_min"),
            col("precipitation_probability_max"),
        )

        def at(values: list[Any], i: int) -> Any:
            return values[i] if i < len(values) else None

        return WeatherOutput(
            location=ResolvedLocation(
                name=place.get("name") or name.strip(),
                region=place.get("admin1"),
                country=place.get("country"),
                country_code=place.get("country_code"),
                latitude=lat,
                longitude=lon,
                timezone=data.get("timezone") or place.get("timezone") or "UTC",
            ),
            current=CurrentWeather(
                observed_at=str(cur.get("time", "")),
                temperature_c=cur["temperature_2m"],
                feels_like_c=cur.get("apparent_temperature"),
                humidity_pct=cur.get("relative_humidity_2m"),
                precipitation_mm=cur.get("precipitation"),
                wind_kmh=cur.get("wind_speed_10m"),
                condition=describe(cur.get("weather_code")),
                is_day=bool(cur["is_day"]) if cur.get("is_day") is not None else None,
            ),
            daily=[
                DailyForecast(
                    date=str(d),
                    condition=describe(at(codes, i)),
                    max_c=at(maxes, i),
                    min_c=at(mins, i),
                    precipitation_probability_pct=at(pops, i),
                )
                for i, d in enumerate(dates)
            ],
            other_matches=others,
        )

    def ui_block(self, data: dict[str, Any]) -> dict[str, Any] | None:
        return {"type": "weather", **data}
