"""Async client for the Open-Meteo geocoding and forecast APIs (no API key needed)."""

from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any

import httpx

import config
from weatherwise.models import Forecast, HourlyWeather, Location

logger = logging.getLogger(__name__)

HOURLY_VARIABLES = [
    "temperature_2m",
    "apparent_temperature",
    "precipitation_probability",
    "precipitation",
    "weather_code",
    "wind_speed_10m",
    "uv_index",
    "is_day",  # used to avoid recommending daylight activities at night
]


class WeatherWiseError(Exception):
    """Base error. The message is safe to show to the user."""


class WeatherAPIError(WeatherWiseError):
    """Network problem, bad status code or unexpected response."""


class LocationNotFoundError(WeatherWiseError):
    pass


class AmbiguousLocationError(WeatherWiseError):
    def __init__(self, query: str, candidates: list[Location]) -> None:
        self.query = query
        self.candidates = candidates
        names = "; ".join(c.label for c in candidates)
        super().__init__(f"Several places match '{query}': {names}. Please say which one you mean.")


class OpenMeteoClient:
    def __init__(
        self,
        http: httpx.AsyncClient | None = None,
        timeout: float = config.HTTP_TIMEOUT_SECONDS,
        cache_ttl: float = config.CACHE_TTL_SECONDS,
    ) -> None:
        self._http = http or httpx.AsyncClient(timeout=timeout)
        self._cache_ttl = cache_ttl
        self._cache: dict[tuple[str, Any], tuple[float, Any]] = {}

    async def aclose(self) -> None:
        await self._http.aclose()

    # -- low level -----------------------------------------------------------
    async def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._http.get(url, params=params)
        except httpx.TimeoutException as exc:
            logger.warning("Timeout calling %s", url)
            raise WeatherAPIError("The weather service took too long to respond. Please try again.") from exc
        except httpx.HTTPError as exc:
            logger.warning("Network error calling %s: %s", url, exc)
            raise WeatherAPIError("Could not reach the weather service. Check your internet connection.") from exc

        try:
            data = response.json()
        except ValueError as exc:
            logger.error("Invalid JSON from %s (status %s)", url, response.status_code)
            raise WeatherAPIError("The weather service returned an unreadable response.") from exc

        if response.status_code >= 400 or (isinstance(data, dict) and data.get("error")):
            reason = data.get("reason") if isinstance(data, dict) else None
            logger.error("API error from %s: %s %s", url, response.status_code, reason)
            raise WeatherAPIError(f"The weather service reported an error: {reason or response.status_code}.")
        if not isinstance(data, dict):
            raise WeatherAPIError("The weather service returned an unexpected response.")
        return data

    def _cache_get(self, key: tuple[str, Any]) -> Any | None:
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < self._cache_ttl:
            return hit[1]
        return None

    def _cache_put(self, key: tuple[str, Any], value: Any) -> None:
        self._cache[key] = (time.monotonic(), value)

    # -- geocoding -----------------------------------------------------------
    async def search_locations(self, name: str, count: int = 10) -> list[Location]:
        data = await self._get_json(
            config.GEOCODING_URL, {"name": name, "count": count, "language": "en", "format": "json"}
        )
        locations: list[Location] = []
        for item in data.get("results") or []:
            try:
                locations.append(
                    Location(
                        name=item["name"],
                        latitude=float(item["latitude"]),
                        longitude=float(item["longitude"]),
                        country=item.get("country"),
                        region=item.get("admin1"),
                        timezone=item.get("timezone"),
                        population=item.get("population"),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue  # skip malformed entries
        return locations

    async def resolve_location(self, city: str) -> Location:
        """Turn 'Pune' or 'Springfield, Illinois' into one Location.

        Raises LocationNotFoundError or AmbiguousLocationError.
        """
        query = (city or "").strip()
        if len(query) < 2:
            raise LocationNotFoundError("Please tell me which city you mean.")

        key = ("geo", query.lower())
        cached = self._cache_get(key)
        if cached:
            return cached

        name, *qualifiers = [p.strip() for p in query.split(",") if p.strip()]
        candidates = await self.search_locations(name)
        if not candidates:
            raise LocationNotFoundError(f"I could not find a place called '{query}'. Check the spelling?")

        # "City, Region/Country" -> keep only results matching the extra words.
        if qualifiers:
            def matches(loc: Location) -> bool:
                haystack = f"{loc.region or ''} {loc.country or ''}".lower()
                return all(q.lower() in haystack for q in qualifiers)

            filtered = [c for c in candidates if matches(c)]
            candidates = filtered or candidates

        exact = [c for c in candidates if c.name.lower() == name.lower()]
        candidates = exact or candidates

        chosen = self._pick_dominant(candidates)
        if chosen is None:
            raise AmbiguousLocationError(query, candidates[:5])
        self._cache_put(key, chosen)
        return chosen

    @staticmethod
    def _pick_dominant(candidates: list[Location]) -> Location | None:
        """Pick the obvious match: the only one, or one much bigger than the rest."""
        if len(candidates) == 1:
            return candidates[0]
        ranked = sorted(candidates, key=lambda c: c.population or 0, reverse=True)
        top, second = ranked[0].population or 0, ranked[1].population or 0
        if top > 0 and top >= 5 * second:
            return ranked[0]
        return None

    # -- forecast ------------------------------------------------------------
    async def get_forecast(self, location: Location) -> Forecast:
        """Hourly forecast for the next 16 days in the location's own timezone (cached)."""
        key = ("forecast", (round(location.latitude, 3), round(location.longitude, 3)))
        cached = self._cache_get(key)
        if cached:
            return cached

        data = await self._get_json(
            config.FORECAST_URL,
            {
                "latitude": location.latitude,
                "longitude": location.longitude,
                "hourly": ",".join(HOURLY_VARIABLES),
                "timezone": "auto",
                "forecast_days": config.FORECAST_DAYS,
            },
        )
        forecast = self._parse_forecast(location, data)
        self._cache_put(key, forecast)
        return forecast

    @staticmethod
    def _parse_forecast(location: Location, data: dict[str, Any]) -> Forecast:
        hourly = data.get("hourly")
        if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
            raise WeatherAPIError("The weather service returned a forecast without hourly data.")

        times = hourly["time"]

        def value(name: str, i: int) -> Any:
            series = hourly.get(name)
            return series[i] if isinstance(series, list) and i < len(series) else None

        hours: list[HourlyWeather] = []
        for i, raw_time in enumerate(times):
            try:
                when = datetime.fromisoformat(raw_time)
            except (TypeError, ValueError) as exc:
                raise WeatherAPIError("The weather service returned an invalid time value.") from exc
            code, is_day = value("weather_code", i), value("is_day", i)
            hours.append(
                HourlyWeather(
                    time=when,
                    temperature_c=value("temperature_2m", i),
                    apparent_temperature_c=value("apparent_temperature", i),
                    precipitation_probability=value("precipitation_probability", i),
                    precipitation_mm=value("precipitation", i),
                    weather_code=int(code) if code is not None else None,
                    wind_speed_kmh=value("wind_speed_10m", i),
                    uv_index=value("uv_index", i),
                    is_day=bool(is_day) if is_day is not None else None,
                )
            )
        return Forecast(
            location=location,
            timezone=str(data.get("timezone") or location.timezone or "UTC"),
            utc_offset_seconds=int(data.get("utc_offset_seconds") or 0),
            hours=hours,
        )
