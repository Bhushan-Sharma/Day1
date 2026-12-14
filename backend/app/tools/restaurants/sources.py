"""Where restaurant data comes from. One interface, two sources:

- Geoapify Places (OpenStreetMap-based, free tier, needs GEOAPIFY_API_KEY): preferred.
- Overpass (OpenStreetMap, no key): default, best effort.

Both return the same `Restaurant` model, built only from fields the source provided.
"""

import asyncio
import math
import re
import time
from typing import Any, Protocol

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.tools.base import ToolError
from app.tools.http import ProviderAdapter


class Restaurant(BaseModel):
    id: str = Field(description="Stable id, e.g. 'osm:node/123'")
    name: str
    cuisines: list[str] = Field(default_factory=list)
    address: str | None = None
    latitude: float
    longitude: float
    distance_km: float
    opening_hours: str | None = Field(
        default=None, description="As published by the source (OpenStreetMap syntax)"
    )
    phone: str | None = None
    website: str | None = None
    reservation: str | None = Field(
        default=None, description="OpenStreetMap reservation tag: yes/no/required/..."
    )
    map_url: str | None = None


class RestaurantSource(Protocol):
    name: str

    async def search(
        self,
        lat: float,
        lon: float,
        radius_m: int,
        cuisine: str | None,
        name: str | None,
        limit: int,
    ) -> list[Restaurant]: ...


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def _safe_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    url: str = value.strip()
    if re.match(r"^https?://", url, re.I):
        return url[:500]
    if re.match(r"^[\w.-]+\.[a-z]{2,}(/\S*)?$", url, re.I):  # "example.com" without scheme
        return "https://" + url[:490]
    return None


def _text(value: Any, limit: int = 200) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return " ".join(value.split())[:limit]


def _cuisines(value: Any) -> list[str]:
    if not isinstance(value, str):
        return []
    return [c.strip().replace("_", " ") for c in value.split(";") if c.strip()][:6]


def _address(tags: dict[str, Any]) -> str | None:
    parts = [
        " ".join(p for p in (tags.get("addr:housenumber"), tags.get("addr:street")) if p),
        tags.get("addr:suburb"),
        tags.get("addr:city"),
        tags.get("addr:postcode"),
    ]
    joined = ", ".join(p for p in parts if isinstance(p, str) and p.strip())
    return _text(joined)


def viewbox(lat: float, lon: float, radius_m: int) -> str:
    """Nominatim viewbox (left,top,right,bottom) around a point."""
    dlat = radius_m / 111_000
    dlon = radius_m / (111_000 * max(math.cos(math.radians(lat)), 0.01))
    return f"{lon - dlon:.5f},{lat + dlat:.5f},{lon + dlon:.5f},{lat - dlat:.5f}"


def overpass_regex(value: str) -> str:
    """Case-insensitive Overpass regex for user text (letters, digits, spaces, - ' & .)."""
    return re.sub(r"([.&+*?^$()\[\]{}|\\])", r"\\\\\1", value.strip())


_OVERPASS_COOLDOWN_SECONDS = 60.0
_overpass_down_until = 0.0


class OverpassSource(ProviderAdapter):
    """After a failure the source rests for a minute, failing fast instead of making every
    restaurant question wait for a busy public server."""

    name = "OpenStreetMap (Overpass)"

    async def fetch(self, query: str) -> list[Any]:
        """Run an Overpass query; returns its elements. Shared by all place searches."""
        global _overpass_down_until
        if time.monotonic() < _overpass_down_until:
            raise ToolError(
                "provider_unavailable",
                "OpenStreetMap search is busy right now. Try again in a minute.",
            )
        try:
            data = await self.get_json(
                get_settings().overpass_url, params={"data": query}, request_timeout=12
            )
        except ToolError as exc:
            if exc.retryable:
                _overpass_down_until = time.monotonic() + _OVERPASS_COOLDOWN_SECONDS
            raise
        elements = data.get("elements") if isinstance(data, dict) else None
        if not isinstance(elements, list):
            raise ToolError("invalid_provider_response", "OpenStreetMap returned unexpected data.")
        return elements

    async def search(
        self,
        lat: float,
        lon: float,
        radius_m: int,
        cuisine: str | None,
        name: str | None,
        limit: int,
    ) -> list[Restaurant]:
        filters = '["amenity"="restaurant"]["name"]'
        if cuisine:
            filters += f'["cuisine"~"{overpass_regex(cuisine)}",i]'
        if name:
            filters += f'["name"~"{overpass_regex(name)}",i]'
        query = (
            f"[out:json][timeout:10];nwr{filters}(around:{radius_m},{lat:.6f},{lon:.6f});"
            "out center tags 80;"
        )
        elements = await self.fetch(query)
        out: list[Restaurant] = []
        for el in elements:
            if not isinstance(el, dict) or not isinstance(el.get("tags"), dict):
                continue
            tags = el["tags"]
            point = el.get("center") or el
            try:
                rlat, rlon = float(point["lat"]), float(point["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            title = _text(tags.get("name"), 120)
            if not title:
                continue
            osm = f"{el.get('type')}/{el.get('id')}"
            out.append(
                Restaurant(
                    id=f"osm:{osm}",
                    name=title,
                    cuisines=_cuisines(tags.get("cuisine")),
                    address=_address(tags),
                    latitude=rlat,
                    longitude=rlon,
                    distance_km=haversine_km(lat, lon, rlat, rlon),
                    opening_hours=_text(tags.get("opening_hours")),
                    phone=_text(tags.get("phone") or tags.get("contact:phone"), 60),
                    website=_safe_url(tags.get("website") or tags.get("contact:website")),
                    reservation=_text(tags.get("reservation"), 30),
                    map_url=f"https://www.openstreetmap.org/{osm}",
                )
            )
        out.sort(key=lambda r: r.distance_km)
        return out[:limit]


class GeoapifySource(ProviderAdapter):
    name = "Geoapify (OpenStreetMap data)"
    base_url = "https://api.geoapify.com/v2"

    def __init__(self, api_key: str, **kw: Any):
        super().__init__(**kw)
        self._key = api_key

    async def search(
        self,
        lat: float,
        lon: float,
        radius_m: int,
        cuisine: str | None,
        name: str | None,
        limit: int,
    ) -> list[Restaurant]:
        category = "catering.restaurant"
        if cuisine:
            category += "." + re.sub(r"[^a-z_]", "", cuisine.lower().replace(" ", "_"))
        params: dict[str, Any] = {
            "categories": category,
            "filter": f"circle:{lon:.6f},{lat:.6f},{radius_m}",
            "bias": f"proximity:{lon:.6f},{lat:.6f}",
            "limit": 50 if name else limit,
            "apiKey": self._key,
        }
        data = await self.get_json("/places", params=params, request_timeout=15)
        features = data.get("features") if isinstance(data, dict) else None
        if not isinstance(features, list):
            raise ToolError("invalid_provider_response", "Geoapify returned unexpected data.")
        out: list[Restaurant] = []
        for f in features:
            props = f.get("properties") if isinstance(f, dict) else None
            if not isinstance(props, dict):
                continue
            raw = (props.get("datasource") or {}).get("raw") or {}
            title = _text(props.get("name"), 120)
            if not title or (name and name.casefold() not in title.casefold()):
                continue
            try:
                rlat, rlon = float(props["lat"]), float(props["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            osm_id = raw.get("osm_id")
            osm_type = {"n": "node", "w": "way", "r": "relation"}.get(str(raw.get("osm_type")))
            out.append(
                Restaurant(
                    id=f"geoapify:{props.get('place_id')}",
                    name=title,
                    cuisines=_cuisines(raw.get("cuisine")),
                    address=_text(props.get("formatted")),
                    latitude=rlat,
                    longitude=rlon,
                    distance_km=haversine_km(lat, lon, rlat, rlon),
                    opening_hours=_text(raw.get("opening_hours") or props.get("opening_hours")),
                    phone=_text(raw.get("phone") or (props.get("contact") or {}).get("phone"), 60),
                    website=_safe_url(raw.get("website") or props.get("website")),
                    reservation=_text(raw.get("reservation"), 30),
                    map_url=(
                        f"https://www.openstreetmap.org/{osm_type}/{osm_id}"
                        if osm_type and osm_id
                        else None
                    ),
                )
            )
        out.sort(key=lambda r: r.distance_km)
        return out[:limit]


_NOMINATIM_INTERVAL_SECONDS = 1.1  # usage policy: at most 1 request per second
_nominatim_lock = asyncio.Lock()
_nominatim_last = 0.0
_NOMINATIM_KINDS = {"restaurant", "fast_food", "cafe", "food_court"}


class NominatimSource(ProviderAdapter):
    """OpenStreetMap's own search service (no key). Low volume only: requests are spaced
    at least one second apart, results are cached by the executor, and the shared client
    sends an identifying User-Agent, as the usage policy requires."""

    name = "OpenStreetMap (Nominatim)"
    base_url = "https://nominatim.openstreetmap.org"

    async def throttled(self, params: dict[str, Any]) -> Any:
        global _nominatim_last
        async with _nominatim_lock:
            wait = _nominatim_last + _NOMINATIM_INTERVAL_SECONDS - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                return await self.get_json("/search", params=params, request_timeout=10)
            finally:
                _nominatim_last = time.monotonic()

    async def search(
        self,
        lat: float,
        lon: float,
        radius_m: int,
        cuisine: str | None,
        name: str | None,
        limit: int,
    ) -> list[Restaurant]:
        data = await self.throttled(
            {
                "q": name or "restaurant",
                "format": "jsonv2",
                "limit": 40,
                "extratags": 1,
                "addressdetails": 1,
                "bounded": 1,
                "viewbox": viewbox(lat, lon, radius_m),
            }
        )
        if not isinstance(data, list):
            raise ToolError("invalid_provider_response", "OpenStreetMap returned unexpected data.")
        out: list[Restaurant] = []
        for item in data:
            if not isinstance(item, dict) or item.get("category") != "amenity":
                continue
            if item.get("type") not in (_NOMINATIM_KINDS if name else {"restaurant"}):
                continue
            raw_tags = item.get("extratags")
            tags: dict[str, Any] = raw_tags if isinstance(raw_tags, dict) else {}
            title = _text(item.get("name"), 120)
            try:
                rlat, rlon = float(item["lat"]), float(item["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            distance = haversine_km(lat, lon, rlat, rlon)
            if not title or distance > radius_m / 1000:
                continue
            cuisines = _cuisines(tags.get("cuisine"))
            if cuisine and not any(cuisine.casefold() in c.casefold() for c in [*cuisines, title]):
                continue
            raw_addr = item.get("address")
            addr: dict[str, Any] = raw_addr if isinstance(raw_addr, dict) else {}
            street = " ".join(
                p for p in (addr.get("house_number"), addr.get("road")) if isinstance(p, str)
            )
            address = ", ".join(
                p
                for p in (
                    street,
                    addr.get("suburb") or addr.get("neighbourhood"),
                    addr.get("city") or addr.get("town"),
                    addr.get("postcode"),
                )
                if isinstance(p, str) and p.strip()
            )
            osm = f"{item.get('osm_type')}/{item.get('osm_id')}"
            out.append(
                Restaurant(
                    id=f"osm:{osm}",
                    name=title,
                    cuisines=cuisines,
                    address=_text(address),
                    latitude=rlat,
                    longitude=rlon,
                    distance_km=distance,
                    opening_hours=_text(tags.get("opening_hours")),
                    phone=_text(tags.get("phone") or tags.get("contact:phone"), 60),
                    website=_safe_url(tags.get("website") or tags.get("contact:website")),
                    reservation=_text(tags.get("reservation"), 30),
                    map_url=f"https://www.openstreetmap.org/{osm}",
                )
            )
        out.sort(key=lambda r: r.distance_km)
        return out[:limit]


class FallbackSource:
    """Tries each source in order; the first that answers wins."""

    def __init__(self, *sources: RestaurantSource):
        self.sources = sources
        self.name = sources[0].name

    async def search(
        self,
        lat: float,
        lon: float,
        radius_m: int,
        cuisine: str | None,
        name: str | None,
        limit: int,
    ) -> list[Restaurant]:
        first_error: ToolError | None = None
        for source in self.sources:
            try:
                found = await source.search(lat, lon, radius_m, cuisine, name, limit)
            except ToolError as exc:
                if not exc.retryable and exc.code != "provider_unavailable":
                    raise  # a real rejection, not an outage: don't hide it
                first_error = first_error or exc
                continue
            self.name = source.name
            return found
        raise first_error or ToolError("provider_unavailable", "No restaurant source configured.")


def configured_source() -> RestaurantSource:
    key = get_settings().geoapify_api_key
    if key is not None and key.get_secret_value().strip():  # "GEOAPIFY_API_KEY=" = unset
        return GeoapifySource(key.get_secret_value().strip())
    # No key: Nominatim (fast, reliable at low volume), then Overpass if it is down.
    return FallbackSource(NominatimSource(), OverpassSource())
