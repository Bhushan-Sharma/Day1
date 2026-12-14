from datetime import date, datetime, timedelta

import pytest

import config
from weatherwise.dates import resolve_date
from weatherwise.models import HourlyWeather
from weatherwise.scoring import find_best_windows, rating_for, resolve_activity, score_hour

CYCLING = config.ACTIVITY_PROFILES["cycling"]
WALKING = config.ACTIVITY_PROFILES["walking"]
PICNIC = config.ACTIVITY_PROFILES["picnic"]
DAY = datetime(2026, 12, 12)


def hour(h: int, **overrides) -> HourlyWeather:
    values = dict(
        time=DAY + timedelta(hours=h),
        temperature_c=22.0,
        apparent_temperature_c=22.0,
        precipitation_probability=0.0,
        precipitation_mm=0.0,
        weather_code=0,
        wind_speed_kmh=5.0,
        uv_index=2.0,
        is_day=True,
    )
    values.update(overrides)
    return HourlyWeather(**values)


def test_perfect_hour_scores_100():
    result = score_hour(hour(9), CYCLING)
    assert result.score == 100
    assert result.missing == []


def test_scoring_is_deterministic():
    h = hour(9, wind_speed_kmh=25, precipitation_probability=30)
    assert score_hour(h, CYCLING).score == score_hour(h, CYCLING).score


def test_cycling_punishes_wind_more_than_walking():
    windy = hour(9, wind_speed_kmh=35)
    assert score_hour(windy, CYCLING).score < score_hour(windy, WALKING).score


def test_cycling_punishes_rain_more_than_walking():
    rainy = hour(9, precipitation_probability=50)
    assert score_hour(rainy, CYCLING).penalties["rain"] > score_hour(rainy, WALKING).penalties["rain"]


def test_heat_lowers_score():
    assert score_hour(hour(14, apparent_temperature_c=38), WALKING).score < 70


def test_thunderstorm_and_night_penalties():
    result = score_hour(hour(22, weather_code=95, is_day=False), PICNIC)
    assert result.penalties["condition"] == PICNIC.weight_condition
    assert result.penalties["darkness"] == PICNIC.night_penalty


def test_missing_values_are_skipped_not_invented():
    result = score_hour(hour(9, uv_index=None, precipitation_probability=None), CYCLING)
    assert "uv" not in result.penalties
    assert set(result.missing) == {"uv_index", "precipitation_probability"}


def test_hour_without_temperature_is_not_scored():
    assert score_hour(hour(9, temperature_c=None, apparent_temperature_c=None), CYCLING) is None


def test_score_never_below_zero():
    awful = hour(2, apparent_temperature_c=45, precipitation_probability=100, precipitation_mm=10,
                 wind_speed_kmh=80, uv_index=12, weather_code=99, is_day=False)
    assert score_hour(awful, CYCLING).score == 0


def test_best_window_avoids_rain():
    hours = [hour(h, precipitation_probability=90, precipitation_mm=3, weather_code=63) for h in range(6, 12)]
    hours += [hour(h) for h in range(12, 15)]
    best = find_best_windows(hours, CYCLING, duration_hours=2)[0]
    assert best.start.hour >= 12
    assert best.end - best.start == timedelta(hours=2)
    assert best.rating == "Excellent"
    assert best.reasons  # transparent explanation


def test_returns_three_non_overlapping_windows_sorted_by_score():
    windows = find_best_windows([hour(h, wind_speed_kmh=h) for h in range(24)], CYCLING, 2)
    assert len(windows) == 3
    assert [w.score for w in windows] == sorted((w.score for w in windows), reverse=True)
    for a in windows:
        for b in windows:
            assert a is b or a.end <= b.start or a.start >= b.end


def test_windows_need_consecutive_hours():
    hours = [hour(8), hour(10), hour(12)]  # gaps
    assert find_best_windows(hours, WALKING, 2) == []


def test_not_before_and_hour_range_filters():
    hours = [hour(h) for h in range(24)]
    windows = find_best_windows(hours, WALKING, 1, not_before=DAY + timedelta(hours=18))
    assert all(w.start.hour >= 18 for w in windows)
    windows = find_best_windows(hours, WALKING, 2, start_hour=17, end_hour=21)
    assert all(w.start.hour >= 17 and w.end.hour <= 21 for w in windows)


def test_window_reports_real_aggregates():
    hours = [hour(9, wind_speed_kmh=10, precipitation_probability=5), hour(10, wind_speed_kmh=18, precipitation_probability=20)]
    w = find_best_windows(hours, WALKING, 2)[0]
    assert w.max_wind_speed_kmh == 18
    assert w.max_precipitation_probability == 20
    assert w.avg_temperature_c == 22.0


def test_invalid_duration():
    with pytest.raises(ValueError):
        find_best_windows([hour(9)], WALKING, 0)


def test_activity_aliases_and_ratings():
    assert resolve_activity("Bike").name == "Cycling"
    assert resolve_activity(" walk ").name == "Walking"
    assert resolve_activity("skydiving") is None
    assert [rating_for(s) for s in (95, 65, 45, 10)] == ["Excellent", "Good", "Fair", "Poor"]


def test_resolve_date():
    friday = date(2026, 12, 11)
    assert resolve_date("today", friday) == friday
    assert resolve_date("Tomorrow", friday) == date(2026, 12, 12)
    assert resolve_date("saturday", friday) == date(2026, 12, 12)
    assert resolve_date("friday", friday) == friday
    assert resolve_date("2026-12-20", friday) == date(2026, 12, 20)
    with pytest.raises(ValueError):
        resolve_date("someday", friday)
