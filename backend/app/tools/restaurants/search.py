"""Real tool: find restaurants near a place (OpenStreetMap data)."""

from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import Tool, ToolContext
from app.tools.geo import resolve_location
from app.tools.realtime.weather import OpenMeteo
from app.tools.restaurants.sources import Restaurant, RestaurantSource, configured_source

_TEXT = r"^[\w\s'&.-]+$"

DATA_NOTE = (
    "Community-maintained OpenStreetMap data: listings, opening hours and phone numbers "
    "can be missing or out of date. Suggest the user checks before going."
)


class SearchRestaurantsInput(BaseModel):
    location: str = Field(
        description=(
            "Area AND city together, e.g. 'Sector 22, Chandigarh' or 'Bandra, Mumbai'; a "
            "city alone is fine. Never pass an area or sector name without its city."
        ),
        min_length=1,
        max_length=100,
    )
    country_code: str | None = Field(
        default=None, description="ISO 3166-1 alpha-2, e.g. 'IN'.", pattern=r"^[A-Za-z]{2}$"
    )
    region: str | None = Field(default=None, description="State/province to disambiguate.")
    cuisine: str | None = Field(
        default=None,
        description="One cuisine in English, e.g. 'italian', 'indian', 'chinese', 'pizza'.",
        max_length=40,
        pattern=_TEXT,
    )
    name: str | None = Field(
        default=None,
        description="Part of a restaurant name to look for.",
        max_length=80,
        pattern=_TEXT,
    )
    radius_km: float = Field(default=3, ge=0.5, le=10)
    limit: int = Field(default=6, ge=1, le=10)


class SearchRestaurantsOutput(BaseModel):
    near: str
    latitude: float
    longitude: float
    radius_km: float
    cuisine: str | None = None
    restaurants: list[Restaurant]
    data_source: str
    note: str = DATA_NOTE


class SearchRestaurantsTool(Tool[SearchRestaurantsInput, SearchRestaurantsOutput]):
    name = "search_restaurants"
    description = (
        "Find restaurants near a place from OpenStreetMap data (name, cuisine, distance, "
        "address, opening hours, phone, website when listed). Use before booking to pick a "
        "real restaurant. Hours and phone numbers may be outdated: say so."
    )
    domain = "restaurant_booking"
    input_model = SearchRestaurantsInput
    output_model = SearchRestaurantsOutput
    activity_label = "Searching restaurants"
    source = "OpenStreetMap contributors"
    # Worst case ~30 s (2 attempts); the public Overpass server is often busy.
    timeout_seconds = 15.0
    max_attempts = 2
    cache_ttl_seconds = 6 * 3600
    # v2: location resolution fixed; drops cached results resolved the old way.
    version = "2"

    def __init__(self, source: RestaurantSource | None = None, geocoder: OpenMeteo | None = None):
        self._source = source
        self._geocoder = geocoder

    async def run(self, args: SearchRestaurantsInput, ctx: ToolContext) -> SearchRestaurantsOutput:
        source = self._source or configured_source()
        where = await resolve_location(
            args.location, args.country_code, args.region, ctx, geocoder=self._geocoder
        )
        lat, lon = where.lat, where.lon
        found = await source.search(
            lat, lon, int(args.radius_km * 1000), args.cuisine, args.name, args.limit
        )
        return SearchRestaurantsOutput(
            near=where.label,
            latitude=lat,
            longitude=lon,
            radius_km=args.radius_km,
            cuisine=args.cuisine,
            restaurants=found,
            data_source=source.name,
        )

    def ui_block(self, data: dict[str, Any]) -> dict[str, Any] | None:
        return {"type": "restaurants", **data}
