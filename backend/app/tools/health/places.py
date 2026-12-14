"""Real tool: find clinics, hospitals, doctors, dentists and pharmacies near a place.

OpenStreetMap data via Nominatim (no key), with Overpass as fallback. This tool only finds
places; it gives no medical advice and books nothing."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.tools.base import Tool, ToolContext, ToolError
from app.tools.geo import resolve_location
from app.tools.realtime.weather import OpenMeteo
from app.tools.restaurants.sources import (
    NominatimSource,
    OverpassSource,
    _address,
    _safe_url,
    _text,
    haversine_km,
    viewbox,
)

Kind = Literal["any", "clinic", "hospital", "doctor", "dentist", "pharmacy"]

# kind -> (Nominatim queries, accepted OSM amenity/healthcare values)
_KINDS: dict[str, tuple[tuple[str, ...], frozenset[str]]] = {
    "any": (("hospital", "clinic"), frozenset({"hospital", "clinic", "doctors", "dentist"})),
    "clinic": (("clinic",), frozenset({"clinic", "doctors"})),
    "hospital": (("hospital",), frozenset({"hospital"})),
    "doctor": (("doctor", "clinic"), frozenset({"doctors", "clinic"})),
    "dentist": (("dentist",), frozenset({"dentist"})),
    "pharmacy": (("pharmacy",), frozenset({"pharmacy"})),
}

# Specialty -> plain words clinics put in their names (OSM rarely tags specialities).
_NAME_WORDS: dict[str, tuple[str, ...]] = {
    "derma": ("skin", "derma"),
    "dent": ("dental", "dentist", "teeth"),
    "ophth": ("eye", "vision", "sight"),
    "eye": ("eye", "vision", "sight"),
    "paed": ("child", "children", "kids"),
    "pedi": ("child", "children", "kids"),
    "ortho": ("ortho", "bone", "joint"),
    "ent": ("ent", "ear"),
    "gyn": ("women", "maternity", "gynae"),
    "cardi": ("heart", "cardiac"),
    "psych": ("mind", "mental", "psychiatry"),
}


_ANIMAL_WORDS = {"pet", "pets", "veterinary", "vet", "animal", "animals"}


def is_for_animals(name: str, tags: dict[str, Any]) -> bool:
    """Veterinary places are sometimes tagged as hospitals or clinics in OpenStreetMap."""
    if str(tags.get("healthcare")) == "veterinary" or tags.get("veterinary"):
        return True
    words = set(name.casefold().replace("'", " ").replace(".", " ").split())
    return bool(words & _ANIMAL_WORDS)


def specialty_words(spec: str | None) -> tuple[str, ...]:
    if not spec:
        return ()
    s = spec.casefold()
    return next((w for k, w in _NAME_WORDS.items() if s.startswith(k)), ())


DATA_NOTE = (
    "Community-maintained OpenStreetMap data: listings, specialities, hours and phone "
    "numbers can be missing or outdated. Call ahead to confirm, and in an emergency call "
    "the local emergency number (112 in India) instead."
)


class HealthPlace(BaseModel):
    id: str
    name: str
    kind: str = Field(description="hospital / clinic / doctors / dentist / pharmacy")
    specialities: list[str] = Field(default_factory=list)
    matches_specialty: bool = False
    address: str | None = None
    latitude: float
    longitude: float
    distance_km: float
    opening_hours: str | None = None
    phone: str | None = None
    website: str | None = None
    emergency: bool | None = Field(default=None, description="Has an emergency department")
    map_url: str | None = None


class FindHealthcareInput(BaseModel):
    location: str = Field(
        description=(
            "Area AND city together, e.g. 'Sector 22, Chandigarh' or 'Bandra, Mumbai'; a "
            "city alone is fine. Never pass an area or sector name without its city."
        ),
        min_length=1,
        max_length=100,
    )
    country_code: str | None = Field(default=None, pattern=r"^[A-Za-z]{2}$")
    region: str | None = Field(default=None, description="State/province to disambiguate.")
    kind: Kind = Field(default="any", description="Type of place to look for.")
    specialty: str | None = Field(
        default=None,
        description="Medical specialty in English if relevant, e.g. 'dermatology', "
        "'paediatrics', 'orthopaedics', 'ophthalmology', 'ent', 'gynaecology'.",
        max_length=40,
        pattern=r"^[A-Za-z][A-Za-z \-]*$",
    )
    radius_km: float = Field(default=5, ge=0.5, le=15)
    limit: int = Field(default=6, ge=1, le=10)


class FindHealthcareOutput(BaseModel):
    near: str
    kind: str
    specialty: str | None
    radius_km: float
    places: list[HealthPlace]
    data_source: str
    note: str = DATA_NOTE


def _specialities(tags: dict[str, Any]) -> list[str]:
    raw = tags.get("healthcare:speciality")
    if not isinstance(raw, str):
        return []
    return [s.strip().replace("_", " ") for s in raw.split(";") if s.strip()][:6]


def _matches(spec: str | None, specialities: list[str], name: str) -> bool:
    """Word-prefix matching, so "ent" never matches inside "Centre"."""
    if not spec:
        return False
    text = " ".join([*specialities, name]).casefold()
    words = text.replace("'", " ").replace(".", " ").replace(",", " ").split()
    stem = spec.casefold()[:6]  # "dermatology" ~ "dermatologist" / "Dermatech"
    if len(stem) >= 5 and any(w.startswith(stem) for w in words):
        return True
    return any(
        w.startswith(k) if len(k) > 3 else w == k for k in specialty_words(spec) for w in words
    )


def _place(
    *,
    osm: str,
    name: str,
    kind: str,
    tags: dict[str, Any],
    address: str | None,
    lat: float,
    lon: float,
    origin: tuple[float, float],
    spec: str | None,
) -> HealthPlace:
    specs = _specialities(tags)
    emergency = tags.get("emergency")
    return HealthPlace(
        id=f"osm:{osm}",
        name=name,
        kind=kind,
        specialities=specs,
        matches_specialty=_matches(spec, specs, name),
        address=address,
        latitude=lat,
        longitude=lon,
        distance_km=haversine_km(origin[0], origin[1], lat, lon),
        opening_hours=_text(tags.get("opening_hours")),
        phone=_text(tags.get("phone") or tags.get("contact:phone"), 60),
        website=_safe_url(tags.get("website") or tags.get("contact:website")),
        emergency={"yes": True, "no": False}.get(str(emergency)) if emergency else None,
        map_url=f"https://www.openstreetmap.org/{osm}",
    )


class HealthNominatim(NominatimSource):
    async def find(
        self, lat: float, lon: float, radius_m: int, kind: str, spec: str | None
    ) -> list[HealthPlace]:
        base, accepted = _KINDS[kind]
        # Specialty words first ("skin clinic"), so specialists are not crowded out by
        # big hospitals in the generic results.
        queries = tuple(f"{w} clinic" for w in specialty_words(spec)[:1]) + base
        seen: dict[str, HealthPlace] = {}
        for q in queries:
            data = await self.throttled(
                {
                    "q": q,
                    "format": "jsonv2",
                    "limit": 40,
                    "extratags": 1,
                    "addressdetails": 1,
                    "bounded": 1,
                    "viewbox": viewbox(lat, lon, radius_m),
                }
            )
            if not isinstance(data, list):
                raise ToolError("invalid_provider_response", "OpenStreetMap returned bad data.")
            for item in data:
                if not isinstance(item, dict) or item.get("category") not in (
                    "amenity",
                    "healthcare",
                ):
                    continue
                kind_found = str(item.get("type"))
                name = _text(item.get("name"), 120)
                if kind_found not in accepted or not name:
                    continue
                try:
                    plat, plon = float(item["lat"]), float(item["lon"])
                except (KeyError, TypeError, ValueError):
                    continue
                raw_tags = item.get("extratags")
                tags: dict[str, Any] = raw_tags if isinstance(raw_tags, dict) else {}
                if is_for_animals(name, tags):
                    continue
                raw_addr = item.get("address")
                addr: dict[str, Any] = raw_addr if isinstance(raw_addr, dict) else {}
                address = _text(
                    ", ".join(
                        str(p)
                        for p in (
                            " ".join(
                                str(x) for x in (addr.get("house_number"), addr.get("road")) if x
                            ),
                            addr.get("suburb") or addr.get("neighbourhood"),
                            addr.get("city") or addr.get("town"),
                            addr.get("postcode"),
                        )
                        if p
                    )
                )
                osm = f"{item.get('osm_type')}/{item.get('osm_id')}"
                place = _place(
                    osm=osm,
                    name=name,
                    kind=kind_found,
                    tags=tags,
                    address=address,
                    lat=plat,
                    lon=plon,
                    origin=(lat, lon),
                    spec=spec,
                )
                if place.distance_km <= radius_m / 1000:
                    seen.setdefault(place.id, place)
        return list(seen.values())


class HealthOverpass(OverpassSource):
    async def find(
        self, lat: float, lon: float, radius_m: int, kind: str, spec: str | None
    ) -> list[HealthPlace]:
        accepted = _KINDS[kind][1]
        values = "|".join(sorted(accepted))
        query = (
            f'[out:json][timeout:10];nwr["amenity"~"^({values})$"]["name"]'
            f"(around:{radius_m},{lat:.6f},{lon:.6f});out center tags 80;"
        )
        out = []
        for el in await self.fetch(query):
            if not isinstance(el, dict) or not isinstance(el.get("tags"), dict):
                continue
            tags = el["tags"]
            point = el.get("center") or el
            try:
                plat, plon = float(point["lat"]), float(point["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            name = _text(tags.get("name"), 120)
            if not name or is_for_animals(name, tags):
                continue
            out.append(
                _place(
                    osm=f"{el.get('type')}/{el.get('id')}",
                    name=name,
                    kind=str(tags.get("amenity")),
                    tags=tags,
                    address=_address(tags),
                    lat=plat,
                    lon=plon,
                    origin=(lat, lon),
                    spec=spec,
                )
            )
        return out


class FindHealthcareTool(Tool[FindHealthcareInput, FindHealthcareOutput]):
    name = "find_healthcare"
    description = (
        "Find real clinics, hospitals, doctors, dentists or pharmacies near a place "
        "(OpenStreetMap). Use after you know the user's location and, if relevant, the kind "
        "of specialist their problem needs. Places matching the specialty are listed first."
    )
    domain = "healthcare_appointment"
    input_model = FindHealthcareInput
    output_model = FindHealthcareOutput
    activity_label = "Finding clinics nearby"
    source = "OpenStreetMap contributors"
    timeout_seconds = 30.0
    max_attempts = 2
    cache_ttl_seconds = 6 * 3600
    # v2: location resolution fixed; drops cached results resolved the old way.
    version = "4"

    def __init__(
        self,
        nominatim: HealthNominatim | None = None,
        overpass: HealthOverpass | None = None,
        geocoder: OpenMeteo | None = None,
    ):
        self._nominatim = nominatim
        self._overpass = overpass
        self._geocoder = geocoder

    async def run(self, args: FindHealthcareInput, ctx: ToolContext) -> FindHealthcareOutput:
        where = await resolve_location(
            args.location,
            args.country_code,
            args.region,
            ctx,
            geocoder=self._geocoder,
            nominatim=self._nominatim,
        )
        lat, lon = where.lat, where.lon
        radius_m = int(args.radius_km * 1000)
        source_name = NominatimSource.name
        try:
            found = await (self._nominatim or HealthNominatim()).find(
                lat, lon, radius_m, args.kind, args.specialty
            )
        except ToolError as exc:
            if not exc.retryable:
                raise
            source_name = OverpassSource.name
            found = await (self._overpass or HealthOverpass()).find(
                lat, lon, radius_m, args.kind, args.specialty
            )
        found.sort(key=lambda p: (not p.matches_specialty, p.distance_km))
        return FindHealthcareOutput(
            near=where.label,
            kind=args.kind,
            specialty=args.specialty,
            radius_km=args.radius_km,
            places=found[: args.limit],
            data_source=source_name,
        )

    def ui_block(self, data: dict[str, Any]) -> dict[str, Any] | None:
        return {"type": "healthcare_places", **data}
