"""Web search and the clinic finder."""

import json
from datetime import UTC, datetime

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.orchestrator.graph import Triage
from app.tools.base import ToolContext, ToolError
from app.tools.health.places import (
    FindHealthcareInput,
    FindHealthcareTool,
    HealthNominatim,
    HealthOverpass,
)
from app.tools.realtime import web_search
from app.tools.realtime.weather import OpenMeteo
from app.tools.realtime.web_search import Tavily, WebSearchInput, WebSearchTool, Wikipedia
from app.tools.restaurants import sources
from tests.conftest import new_conversation, send

CTX = ToolContext(None, None, "Asia/Kolkata", datetime(2026, 12, 11, 8, 30, tzinfo=UTC))


def http(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def fast_osm(monkeypatch):
    monkeypatch.setattr(sources, "_NOMINATIM_INTERVAL_SECONDS", 0.0)
    monkeypatch.setattr(sources, "_overpass_down_until", 0.0)


# ---------- web search ----------


async def test_tavily_results_are_cleaned_and_key_sent_in_header():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Final <b>report</b>",
                        "url": "https://example.com/a",
                        "content": "Mumbai &amp; Vidarbha ...",
                        "published_date": "2026-03-01",
                    },
                    {"title": "bad", "url": "javascript:alert(1)", "content": "x"},
                ]
            },
        )

    tool = WebSearchTool(Tavily("tvly-secret", client=http(handler)))
    out = await tool.run(WebSearchInput(query="Ranji final", recency="month"), CTX)
    assert [r.url for r in out.results] == ["https://example.com/a"]
    assert out.results[0].title == "Final report" and out.results[0].snippet.startswith("Mumbai &")
    assert out.live_web and "Live web" in out.note
    body = json.loads(seen[0].content)
    assert body["time_range"] == "month" and "tvly-secret" not in json.dumps(body)
    assert seen[0].headers["authorization"] == "Bearer tvly-secret"


async def test_wikipedia_fallback_is_labelled_not_live(monkeypatch):
    payload = {
        "query": {
            "search": [
                {
                    "title": "Ranji Trophy",
                    "snippet": "the <span>premier</span>",
                    "timestamp": "2026-11-30T10:00:00Z",
                }
            ]
        }
    }
    tool = WebSearchTool(Wikipedia(client=http(lambda r: httpx.Response(200, json=payload))))
    out = await tool.run(WebSearchInput(query="Ranji Trophy"), CTX)
    assert out.results[0].url == "https://en.wikipedia.org/wiki/Ranji_Trophy"
    assert out.results[0].snippet == "the premier" and out.live_web is False
    assert "not a live web search" in out.note
    monkeypatch.setattr(get_settings(), "tavily_api_key", None)
    assert isinstance(web_search.configured_search(), Wikipedia)
    monkeypatch.setattr(get_settings(), "tavily_api_key", SecretStr("tvly-x"))
    assert isinstance(web_search.configured_search(), Tavily)


def test_empty_results_make_no_card():
    tool = WebSearchTool()
    assert tool.ui_block({"results": []}) is None


# ---------- clinic finder ----------

GEO = {
    "results": [
        {
            "name": "Chandigarh",
            "latitude": 30.7333,
            "longitude": 76.7794,
            "admin1": "Chandigarh",
            "country": "India",
        }
    ]
}
NOMINATIM = {
    "hospital": [
        {
            "category": "amenity",
            "type": "hospital",
            "name": "PGIMER",
            "lat": "30.7650",
            "lon": "76.7750",
            "osm_type": "way",
            "osm_id": 1,
            "extratags": {"emergency": "yes", "phone": "0172 2746018"},
            "address": {"road": "Madhya Marg", "suburb": "Sector 12", "city": "Chandigarh"},
        },
    ],
    "clinic": [
        {
            "category": "amenity",
            "type": "clinic",
            "name": "Skin Care Clinic",
            "lat": "30.7400",
            "lon": "76.7800",
            "osm_type": "node",
            "osm_id": 2,
            "extratags": {"healthcare:speciality": "dermatology"},
            "address": {},
        },
        {
            "category": "amenity",
            "type": "pharmacy",
            "name": "Chemist",
            "lat": "30.7334",
            "lon": "76.7795",
            "osm_type": "node",
            "osm_id": 3,
        },
    ],
}


def geocoder() -> OpenMeteo:
    return OpenMeteo(http(lambda r: httpx.Response(200, json=GEO)))


async def test_finder_lists_specialty_matches_first():
    queries: list[str] = []

    def handler(request):
        q = request.url.params["q"]
        queries.append(q)
        return httpx.Response(200, json=NOMINATIM.get(q, []))

    tool = FindHealthcareTool(HealthNominatim(http(handler)), geocoder=geocoder())
    out = await tool.run(FindHealthcareInput(location="Chandigarh", specialty="dermatology"), CTX)
    assert queries == ["skin clinic", "hospital", "clinic"]
    assert [p.name for p in out.places] == ["Skin Care Clinic", "PGIMER"]  # pharmacy excluded
    skin, pgi = out.places
    assert skin.matches_specialty and skin.specialities == ["dermatology"]
    assert pgi.emergency is True and pgi.phone == "0172 2746018" and pgi.kind == "hospital"
    assert "112" in out.note and tool.ui_block(out.model_dump())["type"] == "healthcare_places"


async def test_finder_falls_back_to_overpass():
    overpass = {
        "elements": [
            {
                "type": "node",
                "id": 9,
                "lat": 30.74,
                "lon": 76.78,
                "tags": {"amenity": "dentist", "name": "Smile Dental"},
            }
        ]
    }
    tool = FindHealthcareTool(
        HealthNominatim(http(lambda r: httpx.Response(503))),
        HealthOverpass(http(lambda r: httpx.Response(200, json=overpass))),
        geocoder(),
    )
    out = await tool.run(FindHealthcareInput(location="Chandigarh", kind="dentist"), CTX)
    assert out.places[0].name == "Smile Dental" and "Overpass" in out.data_source


async def test_finder_input_validation_and_unknown_place():
    with pytest.raises(ValueError):
        FindHealthcareInput(location="x", specialty='derm"];out;')
    tool = FindHealthcareTool(geocoder=OpenMeteo(http(lambda r: httpx.Response(200, json={}))))
    with pytest.raises(ToolError) as exc:
        await tool.run(FindHealthcareInput(location="Nowhereville"), CTX)
    assert exc.value.code == "location_not_found"


async def test_health_domain_gets_guidance_and_tools(client, guest, fake):
    fake.triage = Triage(
        domain="healthcare_appointment",
        intent="find_doctor",
        needs_realtime_data=False,
        is_action_request=False,
        confidence=0.9,
    )
    fake.reply = "Where are you, and what is the problem?"
    cid = await new_conversation(client)
    await send(client, cid, "I need a doctor")
    call = fake.chat_calls()[0]
    assert sorted(call.tool_names) == ["find_healthcare", "get_current_time", "web_search"]
    system = call.messages[0].content
    assert "EMERGENCY FIRST" in system and "WHERE the user is" in system
    assert "not available yet" not in system


# ---------- eval scoring (no model needed) ----------


def test_eval_scorers():
    from app.evals.cases import EXTRACTION, TRIAGE
    from app.evals.runner import score_extraction, score_triage
    from app.orchestrator.booking import BookingExtraction

    weather = next(c for c in TRIAGE if c.id == "weather")
    good = Triage(
        domain="realtime_info",
        intent="w",
        needs_realtime_data=True,
        is_action_request=False,
        confidence=1,
    )
    assert score_triage(weather, good) == []
    assert score_triage(weather, good.model_copy(update={"domain": "general"}))

    full = next(c for c in EXTRACTION if c.id == "full_request")
    ok = BookingExtraction(
        intent="book",
        ready_to_book=True,
        restaurant_name="pal dhaba",
        city="Chandigarh",
        date="2026-12-12",
        time="20:00:00",
        party_size=4,
        guest_name="Asha",
    )
    assert score_extraction(full, ok) == []
    guessed = next(c for c in EXTRACTION if c.id == "partial_no_guessing")
    bad = BookingExtraction(
        intent="book", ready_to_book=False, restaurant_name="Virgin Courtyard", party_size=2
    )
    assert any("guessed" in p for p in score_extraction(guessed, bad))


# ---------- location resolution (regression: "Sector 22, Chandigarh" -> Baghdad) ----------


async def test_area_and_city_use_nominatim():
    from app.tools.geo import resolve_location
    from app.tools.restaurants.sources import NominatimSource

    seen: list[str] = []

    def nom(request):
        seen.append(request.url.params["q"])
        return httpx.Response(
            200,
            json=[
                {
                    "lat": "30.7333",
                    "lon": "76.7710",
                    "name": "Sector 22",
                    "address": {"city": "Chandigarh", "country": "India"},
                }
            ],
        )

    where = await resolve_location(
        "Sector 22, Chandigarh", None, None, CTX, nominatim=NominatimSource(http(nom))
    )
    assert seen == ["Sector 22, Chandigarh"]
    assert (where.lat, where.lon) == (30.7333, 76.771)
    assert where.label == "Sector 22, Chandigarh, India"


async def test_city_fallback_prefers_the_users_country():
    from app.tools.geo import resolve_location
    from app.tools.restaurants.sources import NominatimSource

    baghdad = {
        "name": "Sector 22",
        "latitude": 33.39,
        "longitude": 44.47,
        "country": "Iraq",
        "timezone": "Asia/Baghdad",
        "population": 50000,
    }
    chd = {
        "name": "Chandigarh",
        "latitude": 30.73,
        "longitude": 76.78,
        "country": "India",
        "timezone": "Asia/Kolkata",
        "admin1": "Chandigarh",
    }
    asked: list[str] = []

    def geo(request):
        name = request.url.params["name"]
        asked.append(name)
        return httpx.Response(200, json={"results": [baghdad] if name == "Sector 22" else [chd]})

    down = NominatimSource(http(lambda r: httpx.Response(503)))
    where = await resolve_location(
        "Sector 22, Chandigarh", None, None, CTX, geocoder=OpenMeteo(http(geo)), nominatim=down
    )
    assert asked == ["Chandigarh"] and "India" in where.label  # the city part, not "Sector 22"

    # A single ambiguous name: the place in the user's timezone wins over a bigger one abroad.
    abroad = {**chd, "country": "Elsewhere", "timezone": "Europe/London", "population": 10**6}
    local = {**chd, "population": 1000}
    geo2 = OpenMeteo(http(lambda r: httpx.Response(200, json={"results": [abroad, local]})))
    where = await resolve_location("Chandigarh", None, None, CTX, geocoder=geo2)
    assert "India" in where.label


async def test_bare_area_matching_only_a_foreign_district_asks_for_the_city():
    from app.tools.geo import resolve_location

    district = {
        "name": "Sector 22",
        "feature_code": "PPLX",
        "latitude": 33.4,
        "longitude": 44.5,
        "country": "Iraq",
        "timezone": "Asia/Baghdad",
    }
    geo = OpenMeteo(http(lambda r: httpx.Response(200, json={"results": [district]})))
    with pytest.raises(ToolError) as exc:
        await resolve_location("Sector 22", None, None, CTX, geocoder=geo)
    assert exc.value.code == "location_ambiguous" and "which city" in exc.value.message
    # Asked explicitly about that country: fine.
    where = await resolve_location("Sector 22", "IQ", None, CTX, geocoder=geo)
    assert "Iraq" in where.label
    # A foreign *city* (not a district) is a normal request, e.g. restaurants in Paris.
    paris = {
        "name": "Paris",
        "feature_code": "PPLC",
        "latitude": 48.85,
        "longitude": 2.35,
        "country": "France",
        "timezone": "Europe/Paris",
    }
    geo = OpenMeteo(http(lambda r: httpx.Response(200, json={"results": [paris]})))
    assert "France" in (await resolve_location("Paris", None, None, CTX, geocoder=geo)).label


def test_specialty_name_matching():
    from app.tools.health.places import _matches

    assert _matches("dermatology", [], "Dr. Rachna's Skin and Cosmetology Clinic")
    assert _matches("dermatology", [], "Clinic Dermatech")
    assert _matches("ophthalmology", [], "Mirchias Laser Eye Clinic")
    assert not _matches("dermatology", [], "Hope Clinic And Maternity Centre")
    assert not _matches("ent", [], "Centre For Sight")  # "ent" must be a whole word


def test_veterinary_places_are_excluded():
    from app.tools.health.places import is_for_animals

    assert is_for_animals("Government Pet Hospital", {})
    assert is_for_animals("City Hospital", {"healthcare": "veterinary"})
    assert not is_for_animals("Civil Hospital-Sector 22", {})
    assert not is_for_animals("Peterson Clinic", {})
