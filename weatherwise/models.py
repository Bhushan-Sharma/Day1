"""Plain data classes shared by the API client, scoring engine and tools."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone


@dataclass(frozen=True)
class Location:
    name: str
    latitude: float
    longitude: float
    country: str | None = None
    region: str | None = None  # admin1 (state / province)
    timezone: str | None = None
    population: int | None = None

    @property
    def label(self) -> str:
        """Human readable 'City, Region, Country'."""
        return ", ".join(p for p in (self.name, self.region, self.country) if p)


@dataclass(frozen=True)
class HourlyWeather:
    """One forecast hour. `time` is local time at the location. None = not provided by the API."""

    time: datetime
    temperature_c: float | None = None
    apparent_temperature_c: float | None = None
    precipitation_probability: float | None = None  # %
    precipitation_mm: float | None = None
    weather_code: int | None = None
    wind_speed_kmh: float | None = None
    uv_index: float | None = None
    is_day: bool | None = None


@dataclass(frozen=True)
class Forecast:
    location: Location
    timezone: str
    utc_offset_seconds: int
    hours: list[HourlyWeather]

    def local_now(self) -> datetime:
        """Current local time at the location (naive datetime, same style as `hours`)."""
        now = datetime.now(timezone.utc) + timedelta(seconds=self.utc_offset_seconds)
        return now.replace(tzinfo=None)

    def hours_for(self, day: date) -> list[HourlyWeather]:
        return [h for h in self.hours if h.time.date() == day]

    @property
    def first_date(self) -> date | None:
        return self.hours[0].time.date() if self.hours else None

    @property
    def last_date(self) -> date | None:
        return self.hours[-1].time.date() if self.hours else None


@dataclass(frozen=True)
class ActivityProfile:
    """Scoring thresholds for one activity.

    Each factor loses 0 points at the "ok" value and its full weight at the "bad" value
    (linear in between). Weights are the maximum points a factor can remove from 100.
    """

    name: str
    temp_ideal: tuple[float, float]  # feels-like °C range with no penalty
    temp_limit: tuple[float, float]  # feels-like °C where the full penalty applies
    rain_prob_ok: float  # %
    rain_prob_bad: float
    wind_ok: float  # km/h
    wind_bad: float
    uv_ok: float
    uv_bad: float
    weight_temp: float
    weight_rain: float
    weight_wind: float
    weight_uv: float
    weight_condition: float
    night_penalty: float  # points removed when the hour is after dark


@dataclass
class HourScore:
    hour: HourlyWeather
    score: float
    penalties: dict[str, float]
    missing: list[str] = field(default_factory=list)


@dataclass
class WindowRecommendation:
    start: datetime
    end: datetime
    score: float
    rating: str
    avg_temperature_c: float | None
    avg_apparent_temperature_c: float | None
    max_precipitation_probability: float | None
    total_precipitation_mm: float | None
    max_wind_speed_kmh: float | None
    max_uv_index: float | None
    condition: str
    reasons: list[str]
    penalties: dict[str, float]
    missing_data: list[str]
