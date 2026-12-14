"""Application configuration. Everything here can be changed without touching the logic."""

from __future__ import annotations

import os

from dotenv import load_dotenv

from weatherwise.models import ActivityProfile

load_dotenv()  # reads an optional .env file

# --- Open-Meteo -------------------------------------------------------------
GEOCODING_URL = os.getenv("WEATHERWISE_GEOCODING_URL", "https://geocoding-api.open-meteo.com/v1/search")
FORECAST_URL = os.getenv("WEATHERWISE_FORECAST_URL", "https://api.open-meteo.com/v1/forecast")
HTTP_TIMEOUT_SECONDS = float(os.getenv("WEATHERWISE_HTTP_TIMEOUT", "10"))
CACHE_TTL_SECONDS = float(os.getenv("WEATHERWISE_CACHE_TTL", "600"))
FORECAST_DAYS = 16  # Open-Meteo documented maximum
ATTRIBUTION = "Weather data by Open-Meteo.com (https://open-meteo.com/)"

# --- Claude agent -----------------------------------------------------------
# Empty = use the default model of your Claude login / API key.
CLAUDE_MODEL = os.getenv("WEATHERWISE_MODEL") or None
MAX_TURNS = int(os.getenv("WEATHERWISE_MAX_TURNS", "12"))

# --- Logging ----------------------------------------------------------------
LOG_LEVEL = os.getenv("WEATHERWISE_LOG_LEVEL", "INFO").upper()
LOG_FILE = os.getenv("WEATHERWISE_LOG_FILE", "weatherwise.log")

# --- Recommendation engine ----------------------------------------------------
TOP_WINDOWS = 3
MAX_DURATION_HOURS = 12

# Score labels (minimum score -> label), checked top to bottom.
RATINGS: list[tuple[float, str]] = [(80, "Excellent"), (60, "Good"), (40, "Fair"), (0, "Poor")]

SCORE_DISCLAIMER = (
    "Scores are WeatherWise heuristics (0-100) based on forecast data. "
    "They are not certified safety assessments."
)

# Activity rules. Temperatures are feels-like °C, wind in km/h, rain probability in %.
ACTIVITY_PROFILES: dict[str, ActivityProfile] = {
    "walking": ActivityProfile(
        name="Walking",
        temp_ideal=(14, 27), temp_limit=(0, 38),
        rain_prob_ok=20, rain_prob_bad=70,
        wind_ok=20, wind_bad=50,
        uv_ok=5, uv_bad=10,
        weight_temp=35, weight_rain=35, weight_wind=15, weight_uv=15, weight_condition=20,
        night_penalty=10,
    ),
    "running": ActivityProfile(
        name="Running",
        temp_ideal=(8, 20), temp_limit=(-5, 32),
        rain_prob_ok=30, rain_prob_bad=80,
        wind_ok=15, wind_bad=40,
        uv_ok=5, uv_bad=10,
        weight_temp=45, weight_rain=25, weight_wind=25, weight_uv=15, weight_condition=20,
        night_penalty=10,
    ),
    "cycling": ActivityProfile(
        name="Cycling",
        temp_ideal=(12, 26), temp_limit=(0, 36),
        rain_prob_ok=15, rain_prob_bad=50,
        wind_ok=15, wind_bad=35,
        uv_ok=6, uv_bad=10,
        weight_temp=30, weight_rain=45, weight_wind=40, weight_uv=10, weight_condition=25,
        night_penalty=25,
    ),
    "picnic": ActivityProfile(
        name="Picnic",
        temp_ideal=(18, 28), temp_limit=(8, 38),
        rain_prob_ok=10, rain_prob_bad=40,
        wind_ok=15, wind_bad=35,
        uv_ok=6, uv_bad=10,
        weight_temp=35, weight_rain=50, weight_wind=20, weight_uv=15, weight_condition=30,
        night_penalty=60,
    ),
    "gardening": ActivityProfile(
        name="Gardening",
        temp_ideal=(12, 27), temp_limit=(2, 37),
        rain_prob_ok=20, rain_prob_bad=60,
        wind_ok=20, wind_bad=45,
        uv_ok=5, uv_bad=9,
        weight_temp=35, weight_rain=35, weight_wind=15, weight_uv=20, weight_condition=20,
        night_penalty=60,
    ),
    "outdoor photography": ActivityProfile(
        name="Outdoor photography",
        temp_ideal=(8, 28), temp_limit=(-5, 38),
        rain_prob_ok=15, rain_prob_bad=50,
        wind_ok=20, wind_bad=45,
        uv_ok=7, uv_bad=11,
        weight_temp=25, weight_rain=45, weight_wind=20, weight_uv=5, weight_condition=30,
        night_penalty=35,
    ),
}

# Words users (or Claude) may use -> profile key.
ACTIVITY_ALIASES: dict[str, str] = {
    "walk": "walking", "stroll": "walking", "hike": "walking", "hiking": "walking",
    "run": "running", "jog": "running", "jogging": "running",
    "cycle": "cycling", "bike": "cycling", "biking": "cycling", "bicycle": "cycling",
    "bike ride": "cycling",
    "garden": "gardening",
    "photography": "outdoor photography", "photo": "outdoor photography",
    "photos": "outdoor photography", "photoshoot": "outdoor photography",
    "photo shoot": "outdoor photography",
}
