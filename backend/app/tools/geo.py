"""Resolve a user-given location ("Sector 22, Chandigarh", "Pune") to coordinates.

- "area, city" -> OpenStreetMap Nominatim, which knows neighbourhoods and sectors;
- otherwise (or if that fails) -> Open-Meteo city geocoding, preferring the region the
  model passed, else places in the user's own timezone.
"""

from dataclasses import dataclass
from typing import Any

from app.tools.base import ToolContext, ToolError
from app.tools.realtime.weather import OpenMeteo, pick_place
from app.tools.restaurants.sources import NominatimSource


@dataclass(frozen=True)
class Resolved:
    lat: float
    lon: float
    label: str


def _nominatim_label(item: dict[str, Any]) -> str:
    raw = item.get("address")
    addr: dict[str, Any] = raw if isinstance(raw, dict) else {}
    parts = [
        item.get("name"),
        addr.get("city") or addr.get("town") or addr.get("state_district"),
        addr.get("state"),
        addr.get("country"),
    ]
    return ", ".join(dict.fromkeys(str(p) for p in parts if p))


def _foreign_neighbourhood(
    place: dict[str, Any], country_code: str | None, region: str | None, timezone: str
) -> bool:
    """A bare area name ("Sector 22") that only matches a city district abroad is almost
    certainly missing its city, not a request about that foreign district."""
    return (
        not country_code
        and not region
        and str(place.get("feature_code", "")).startswith("PPLX")
        and place.get("timezone") not in (None, timezone)
    )


async def resolve_location(
    location: str,
    country_code: str | None,
    region: str | None,
    ctx: ToolContext,
    *,
    geocoder: OpenMeteo | None = None,
    nominatim: NominatimSource | None = None,
) -> Resolved:
    head, _, rest = location.partition(",")
    if rest.strip():
        params: dict[str, Any] = {
            "q": location,
            "format": "jsonv2",
            "limit": 1,
            "addressdetails": 1,
        }
        if country_code:
            params["countrycodes"] = country_code.lower()
        try:
            found = await (nominatim or NominatimSource()).throttled(params)
        except ToolError:
            found = None  # fall back to city geocoding below
        if isinstance(found, list) and found and isinstance(found[0], dict):
            try:
                return Resolved(
                    float(found[0]["lat"]), float(found[0]["lon"]), _nominatim_label(found[0])
                )
            except (KeyError, TypeError, ValueError):
                pass

    geocoder = geocoder or OpenMeteo()
    # For "area, city" the city is the reliable part; for a single name use it as is.
    candidates = [rest.strip(), head.strip()] if rest.strip() else [head.strip()]
    for name in candidates:
        places = await geocoder.geocode(name, country_code)
        if places:
            place, _ = pick_place(places, region, ctx.timezone)
            if _foreign_neighbourhood(place, country_code, region, ctx.timezone):
                raise ToolError(
                    "location_ambiguous",
                    f"{name!r} only matched a neighbourhood in {place.get('country')}. Ask "
                    "the user which city they mean and pass 'area, city'.",
                )
            try:
                lat, lon = float(place["latitude"]), float(place["longitude"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ToolError("invalid_provider_response", "Place has no coordinates.") from exc
            label = ", ".join(
                p for p in (place.get("name"), place.get("admin1"), place.get("country")) if p
            )
            return Resolved(lat, lon, label)
    raise ToolError("location_not_found", f"No place called {location!r} was found.")
