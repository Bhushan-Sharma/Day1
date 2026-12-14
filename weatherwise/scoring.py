"""Deterministic activity scoring. No network, no AI - plain maths on forecast data.

Every hour starts at 100 points and loses points per factor (temperature, rain, wind,
UV, sky condition, darkness). A window score mixes the average hour with the worst hour.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import config
from weatherwise.models import ActivityProfile, HourlyWeather, HourScore, WindowRecommendation

# WMO weather code -> (description, severity 0..1 for outdoor activities)
WEATHER_CODES: dict[int, tuple[str, float]] = {
    0: ("Clear sky", 0.0), 1: ("Mainly clear", 0.0), 2: ("Partly cloudy", 0.0), 3: ("Overcast", 0.1),
    45: ("Fog", 0.4), 48: ("Rime fog", 0.5),
    51: ("Light drizzle", 0.4), 53: ("Drizzle", 0.5), 55: ("Dense drizzle", 0.6),
    56: ("Freezing drizzle", 0.8), 57: ("Dense freezing drizzle", 0.9),
    61: ("Slight rain", 0.6), 63: ("Rain", 0.8), 65: ("Heavy rain", 1.0),
    66: ("Freezing rain", 1.0), 67: ("Heavy freezing rain", 1.0),
    71: ("Slight snow", 0.6), 73: ("Snow", 0.8), 75: ("Heavy snow", 1.0), 77: ("Snow grains", 0.6),
    80: ("Slight rain showers", 0.6), 81: ("Rain showers", 0.8), 82: ("Violent rain showers", 1.0),
    85: ("Snow showers", 0.8), 86: ("Heavy snow showers", 1.0),
    95: ("Thunderstorm", 1.0), 96: ("Thunderstorm with hail", 1.0), 99: ("Thunderstorm with heavy hail", 1.0),
}


def describe_weather_code(code: int | None) -> str:
    if code is None:
        return "Unknown"
    return WEATHER_CODES.get(code, (f"Weather code {code}", 0.0))[0]


def resolve_activity(activity: str) -> ActivityProfile | None:
    key = (activity or "").strip().lower()
    key = config.ACTIVITY_ALIASES.get(key, key)
    return config.ACTIVITY_PROFILES.get(key)


def rating_for(score: float) -> str:
    for minimum, label in config.RATINGS:
        if score >= minimum:
            return label
    return config.RATINGS[-1][1]


def _ramp(value: float, ok: float, bad: float) -> float:
    """0 at `ok`, 1 at `bad`, linear in between."""
    if bad == ok:
        return 1.0 if value > ok else 0.0
    return min(1.0, max(0.0, (value - ok) / (bad - ok)))


def score_hour(hour: HourlyWeather, profile: ActivityProfile) -> HourScore | None:
    """Score one hour 0-100. Returns None when there is no temperature at all.

    Missing optional values are skipped (never guessed) and listed in `missing`.
    """
    feels = hour.apparent_temperature_c if hour.apparent_temperature_c is not None else hour.temperature_c
    if feels is None:
        return None

    penalties: dict[str, float] = {}
    missing: list[str] = []

    lo, hi = profile.temp_ideal
    cold_limit, hot_limit = profile.temp_limit
    if feels < lo:
        penalties["temperature"] = profile.weight_temp * _ramp(lo - feels, 0, lo - cold_limit)
    else:
        penalties["temperature"] = profile.weight_temp * _ramp(feels, hi, hot_limit)

    rain_parts: list[float] = []
    if hour.precipitation_probability is not None:
        rain_parts.append(_ramp(hour.precipitation_probability, profile.rain_prob_ok, profile.rain_prob_bad))
    else:
        missing.append("precipitation_probability")
    if hour.precipitation_mm is not None:
        rain_parts.append(_ramp(hour.precipitation_mm, 0.0, 2.0))
    penalties["rain"] = profile.weight_rain * max(rain_parts) if rain_parts else 0.0

    if hour.wind_speed_kmh is not None:
        penalties["wind"] = profile.weight_wind * _ramp(hour.wind_speed_kmh, profile.wind_ok, profile.wind_bad)
    else:
        missing.append("wind_speed")

    if hour.uv_index is not None:
        penalties["uv"] = profile.weight_uv * _ramp(hour.uv_index, profile.uv_ok, profile.uv_bad)
    else:
        missing.append("uv_index")

    if hour.weather_code is not None:
        severity = WEATHER_CODES.get(hour.weather_code, ("", 0.0))[1]
        penalties["condition"] = profile.weight_condition * severity
    else:
        missing.append("weather_code")

    if hour.is_day is False:
        penalties["darkness"] = profile.night_penalty

    penalties = {k: round(v, 1) for k, v in penalties.items()}
    score = max(0.0, 100.0 - sum(penalties.values()))
    return HourScore(hour=hour, score=round(score, 1), penalties=penalties, missing=missing)


def _avg(values: list[float | None]) -> float | None:
    real = [v for v in values if v is not None]
    return round(sum(real) / len(real), 1) if real else None


def _max(values: list[float | None]) -> float | None:
    real = [v for v in values if v is not None]
    return max(real) if real else None


def _build_reasons(window: list[HourScore], profile: ActivityProfile, penalties: dict[str, float]) -> list[str]:
    """Plain sentences built from the real numbers, each with the points it cost."""
    hours = [s.hour for s in window]
    reasons: list[str] = []

    def cost(key: str) -> str:
        lost = penalties.get(key, 0.0)
        return f"(-{lost:g} pts)" if lost > 0 else "(no penalty)"

    feels = [h.apparent_temperature_c if h.apparent_temperature_c is not None else h.temperature_c for h in hours]
    t_min, t_max = min(feels), max(feels)  # never None: unscorable hours are excluded
    lo, hi = profile.temp_ideal
    if t_max > hi:
        verdict = f"warmer than the comfortable {lo:g}-{hi:g}°C range"
    elif t_min < lo:
        verdict = f"cooler than the comfortable {lo:g}-{hi:g}°C range"
    else:
        verdict = f"inside the comfortable {lo:g}-{hi:g}°C range"
    reasons.append(f"Feels like {t_min:g}-{t_max:g}°C, {verdict} for {profile.name.lower()} {cost('temperature')}")

    rain = _max([h.precipitation_probability for h in hours])
    precip = sum(h.precipitation_mm or 0.0 for h in hours)
    if rain is not None:
        level = "low" if rain <= profile.rain_prob_ok else "high" if rain >= profile.rain_prob_bad else "moderate"
        reasons.append(f"Rain chance up to {rain:g}% ({level}), {precip:.1f} mm expected {cost('rain')}")
    else:
        reasons.append(f"Rain probability not available; {precip:.1f} mm expected {cost('rain')}")

    wind = _max([h.wind_speed_kmh for h in hours])
    if wind is not None:
        level = "calm" if wind <= profile.wind_ok else "strong" if wind >= profile.wind_bad else "breezy"
        reasons.append(f"Wind up to {wind:g} km/h ({level}) {cost('wind')}")

    uv = _max([h.uv_index for h in hours])
    if uv is not None:
        level = "low" if uv <= profile.uv_ok else "very high" if uv >= profile.uv_bad else "elevated"
        reasons.append(f"UV index up to {uv:g} ({level}) {cost('uv')}")

    if penalties.get("condition", 0) > 0:
        reasons.append(f"Sky condition: {_worst_condition(hours)} {cost('condition')}")
    if penalties.get("darkness", 0) > 0:
        dark = sum(1 for h in hours if h.is_day is False)
        reasons.append(f"{dark} of {len(hours)} hour(s) are after dark {cost('darkness')}")
    return reasons


def _worst_condition(hours: list[HourlyWeather]) -> str:
    codes = [h.weather_code for h in hours if h.weather_code is not None]
    if not codes:
        return "Unknown"
    worst = max(codes, key=lambda c: (WEATHER_CODES.get(c, ("", 0.0))[1], c))
    return describe_weather_code(worst)


def score_window(window: list[HourScore], profile: ActivityProfile) -> WindowRecommendation:
    scores = [s.score for s in window]
    # 70% average + 30% worst hour, so one bad hour drags the window down.
    score = round(0.7 * (sum(scores) / len(scores)) + 0.3 * min(scores), 1)

    keys = sorted({k for s in window for k in s.penalties})
    penalties = {k: round(sum(s.penalties.get(k, 0.0) for s in window) / len(window), 1) for k in keys}
    hours = [s.hour for s in window]
    precip = [h.precipitation_mm for h in hours if h.precipitation_mm is not None]

    return WindowRecommendation(
        start=hours[0].time,
        end=hours[-1].time + timedelta(hours=1),
        score=score,
        rating=rating_for(score),
        avg_temperature_c=_avg([h.temperature_c for h in hours]),
        avg_apparent_temperature_c=_avg([h.apparent_temperature_c for h in hours]),
        max_precipitation_probability=_max([h.precipitation_probability for h in hours]),
        total_precipitation_mm=round(sum(precip), 1) if precip else None,
        max_wind_speed_kmh=_max([h.wind_speed_kmh for h in hours]),
        max_uv_index=_max([h.uv_index for h in hours]),
        condition=_worst_condition(hours),
        reasons=_build_reasons(window, profile, penalties),
        penalties=penalties,
        missing_data=sorted({m for s in window for m in s.missing}),
    )


def find_best_windows(
    hours: list[HourlyWeather],
    profile: ActivityProfile,
    duration_hours: int,
    top_n: int = config.TOP_WINDOWS,
    not_before: datetime | None = None,
    start_hour: int | None = None,
    end_hour: int | None = None,
) -> list[WindowRecommendation]:
    """Best non-overlapping windows of `duration_hours` consecutive hours, best first.

    `not_before` drops hours already in the past. `start_hour`/`end_hour` (0-24) limit
    the time of day, e.g. 17 and 21 for "evening".
    """
    if duration_hours < 1:
        raise ValueError("duration_hours must be at least 1")

    usable: list[HourScore] = []
    for hour in sorted(hours, key=lambda h: h.time):
        if not_before and hour.time < not_before:
            continue
        if start_hour is not None and hour.time.hour < start_hour:
            continue
        if end_hour is not None and hour.time.hour >= end_hour:
            continue
        scored = score_hour(hour, profile)
        if scored:
            usable.append(scored)

    candidates: list[WindowRecommendation] = []
    for i in range(len(usable) - duration_hours + 1):
        chunk = usable[i : i + duration_hours]
        consecutive = all(
            b.hour.time - a.hour.time == timedelta(hours=1) for a, b in zip(chunk, chunk[1:])
        )
        if consecutive:
            candidates.append(score_window(chunk, profile))

    candidates.sort(key=lambda w: (-w.score, w.start))
    chosen: list[WindowRecommendation] = []
    for window in candidates:
        if all(window.end <= c.start or window.start >= c.end for c in chosen):
            chosen.append(window)
        if len(chosen) == top_n:
            break
    return chosen
