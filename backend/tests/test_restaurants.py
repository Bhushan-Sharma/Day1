"""Phase 7: restaurant search (OpenStreetMap) and the deterministic booking workflow."""

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db.models import ActionProposal
from app.db.session import get_sessionmaker
from app.orchestrator import booking
from app.orchestrator.booking import BookingDraft, BookingExtraction
from app.orchestrator.graph import Triage
from app.tools.base import ToolContext, ToolError
from app.tools.catalog import all_tools
from app.tools.realtime.weather import OpenMeteo
from app.tools.registry import ToolRegistry
from app.tools.restaurants import sources
from app.tools.restaurants.search import SearchRestaurantsInput, SearchRestaurantsTool
from app.tools.restaurants.sources import GeoapifySource, OverpassSource, overpass_regex
from tests.conftest import new_conversation, send

NOW = datetime(2026, 12, 11, 8, 30, tzinfo=UTC)  # 14:00 in Asia/Kolkata
TZ = "Asia/Kolkata"
CTX = ToolContext(None, None, TZ, NOW)
RESTAURANT = Triage(
    domain="restaurant_booking",
    intent="book_table",
    needs_realtime_data=False,
    is_action_request=True,
    confidence=0.9,
)
GEO = {
    "results": [
        {
            "name": "Chandigarh",
            "latitude": 30.7363,
            "longitude": 76.7884,
            "admin1": "Chandigarh",
            "country": "India",
            "country_code": "IN",
            "population": 970602,
        }
    ]
}
OVERPASS = {
    "elements": [
        {
            "type": "node",
            "id": 2,
            "lat": 30.7477,
            "lon": 76.7931,
            "tags": {
                "name": "Backpackers",
                "cuisine": "breakfast;american;indian",
                "website": "javascript:alert(1)",
            },
        },
        {
            "type": "node",
            "id": 1,
            "lat": 30.7348,
            "lon": 76.7974,
            "tags": {
                "name": "Virgin Courtyard",
                "opening_hours": "Mo-Su 11:30-23:30",
                "phone": "08699000999",
                "addr:street": "Madhya Marg",
                "addr:postcode": "160007",
                "website": "virgincourtyard.in",
                "reservation": "recommended",
            },
        },
        {"type": "way", "id": 3, "center": {"lat": 30.74, "lon": 76.78}, "tags": {"cuisine": "x"}},
    ]
}


def http(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def geocoder() -> OpenMeteo:
    return OpenMeteo(http(lambda r: httpx.Response(200, json=GEO)))


@pytest.fixture
def registry() -> ToolRegistry:
    return ToolRegistry(all_tools(), Settings(enable_mock_tools=True))


# ---------- sources ----------


async def test_overpass_query_parsing_and_sanitising():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=OVERPASS)

    tool = SearchRestaurantsTool(OverpassSource(http(handler)), geocoder())
    out = await tool.run(SearchRestaurantsInput(location="Chandigarh", cuisine="indian"), CTX)
    query = parse_qs(urlparse(str(seen[0].url)).query)["data"][0]
    assert '["cuisine"~"indian",i]' in query and "(around:3000,30.736300,76.788400)" in query

    assert [r.name for r in out.restaurants] == ["Virgin Courtyard", "Backpackers"]  # by distance
    vc, bp = out.restaurants
    assert vc.id == "osm:node/1" and vc.map_url == "https://www.openstreetmap.org/node/1"
    assert vc.website == "https://virgincourtyard.in" and vc.address == "Madhya Marg, 160007"
    assert vc.opening_hours == "Mo-Su 11:30-23:30" and vc.reservation == "recommended"
    assert bp.website is None and bp.cuisines == ["breakfast", "american", "indian"]
    assert out.near == "Chandigarh, Chandigarh, India" and "OpenStreetMap" in out.note
    assert tool.ui_block(out.model_dump(mode="json"))["type"] == "restaurants"


def test_overpass_regex_escaping_and_input_validation():
    assert overpass_regex("Pal Dhaba") == "Pal Dhaba"
    assert overpass_regex("A.B & C") == r"A\\.B \\& C"
    with pytest.raises(ValueError):
        SearchRestaurantsInput(location="x", name='"];out;')


@pytest.fixture(autouse=True)
def overpass_rested(monkeypatch):
    monkeypatch.setattr(sources, "_overpass_down_until", 0.0)
    monkeypatch.setattr(sources, "_NOMINATIM_INTERVAL_SECONDS", 0.0)


NOMINATIM = [
    {
        "category": "amenity",
        "type": "restaurant",
        "name": "Churi House",
        "lat": "30.7400",
        "lon": "76.7900",
        "osm_type": "way",
        "osm_id": 12,
        "extratags": {"cuisine": "burger;indian", "opening_hours": "Mo-Su 09:00-23:00"},
        "address": {"road": "Madhya Marg", "suburb": "Sector 7", "city": "Chandigarh"},
    },
    {
        "category": "amenity",
        "type": "restaurant",
        "name": "Talwar",
        "lat": "30.7364",
        "lon": "76.7885",
        "osm_type": "node",
        "osm_id": 5,
        "extratags": {},
        "address": {},
    },
    {
        "category": "shop",
        "type": "bakery",
        "name": "Not food place",
        "lat": "30.7364",
        "lon": "76.7885",
        "osm_type": "node",
        "osm_id": 6,
    },
    {
        "category": "amenity",
        "type": "restaurant",
        "name": "Far Away",
        "lat": "31.5",
        "lon": "76.7885",
        "osm_type": "node",
        "osm_id": 7,
    },
]


async def test_nominatim_source_filters_and_parses():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=NOMINATIM)

    src = sources.NominatimSource(http(handler))
    out = await src.search(30.7363, 76.7884, 3000, None, None, 6)
    assert [r.name for r in out] == ["Talwar", "Churi House"]
    churi = out[1]
    assert churi.id == "osm:way/12" and churi.cuisines == ["burger", "indian"]
    assert churi.address == "Madhya Marg, Sector 7, Chandigarh"
    q = parse_qs(seen[0].url.query.decode())
    assert q["q"] == ["restaurant"] and q["bounded"] == ["1"]
    indian = await src.search(30.7363, 76.7884, 3000, "indian", None, 6)
    assert [r.name for r in indian] == ["Churi House"]


async def test_fallback_uses_next_source_when_one_is_down():
    down = sources.NominatimSource(http(lambda r: httpx.Response(503)))
    up = OverpassSource(http(lambda r: httpx.Response(200, json=OVERPASS)))
    chain = sources.FallbackSource(down, up)
    found = await chain.search(30.7363, 76.7884, 3000, None, None, 5)
    assert found[0].name == "Virgin Courtyard" and chain.name == up.name
    both_down = sources.FallbackSource(
        sources.NominatimSource(http(lambda r: httpx.Response(503))),
        OverpassSource(http(lambda r: httpx.Response(502))),
    )
    with pytest.raises(ToolError) as exc:
        await both_down.search(30.7363, 76.7884, 3000, None, None, 5)
    assert exc.value.retryable


async def test_overpass_busy_is_retryable_then_rests():
    calls: list[int] = []

    def busy(request):
        calls.append(1)
        return httpx.Response(504)

    tool = SearchRestaurantsTool(OverpassSource(http(busy)), geocoder())
    with pytest.raises(ToolError) as exc:
        await tool.run(SearchRestaurantsInput(location="Chandigarh"), CTX)
    assert exc.value.retryable
    with pytest.raises(ToolError) as exc:  # cool-down: fail fast, no request, no retry
        await tool.run(SearchRestaurantsInput(location="Chandigarh"), CTX)
    assert not exc.value.retryable and "busy" in exc.value.message and len(calls) == 1


async def test_geoapify_source(monkeypatch):
    seen: list[httpx.Request] = []
    payload = {
        "features": [
            {
                "properties": {
                    "name": "Pal Dhaba",
                    "lat": 30.73,
                    "lon": 76.79,
                    "place_id": "abc",
                    "formatted": "Sector 28, Chandigarh",
                    "datasource": {
                        "raw": {
                            "cuisine": "punjabi",
                            "phone": "+91 1",
                            "osm_id": 9,
                            "osm_type": "n",
                            "opening_hours": "Mo-Su 11:00-23:00",
                        }
                    },
                }
            }
        ]
    }

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=payload)

    out = await GeoapifySource("k", client=http(handler)).search(
        30.7, 76.7, 2000, "indian", None, 5
    )
    q = parse_qs(seen[0].url.query.decode())
    assert q["categories"] == ["catering.restaurant.indian"] and q["apiKey"] == ["k"]
    assert out[0].id == "geoapify:abc" and out[0].map_url == "https://www.openstreetmap.org/node/9"
    monkeypatch.setattr(get_settings(), "geoapify_api_key", SecretStr("k"))
    assert isinstance(sources.configured_source(), GeoapifySource)
    monkeypatch.setattr(get_settings(), "geoapify_api_key", SecretStr(""))
    assert isinstance(sources.configured_source(), sources.FallbackSource)
    monkeypatch.setattr(get_settings(), "geoapify_api_key", None)
    chain = sources.configured_source()
    assert [type(s) for s in chain.sources] == [sources.NominatimSource, OverpassSource]


# ---------- validation ----------


def draft(**kw):
    base = {
        "restaurant_name": "Pal Dhaba",
        "city": "Chandigarh",
        "date": "2026-12-12",
        "time": "20:00",
        "party_size": 2,
        "guest_name": "Asha",
    }
    return BookingDraft(**{**base, **kw})


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({}, None),
        ({"date": "2026-12-10"}, "already passed"),
        ({"date": "2027-06-01"}, "at most 90 days"),
        ({"date": "2026-12-11", "time": "14:10"}, "at least 30 minutes"),
        ({"party_size": 40}, "between 1 and 20"),
        ({"date": "12/12/2026"}, "not a valid date"),
        ({"time": "8pm"}, "not a valid time"),
    ],
)
def test_validation(changes, problem):
    missing, problems = booking.validate(draft(**changes), NOW, TZ)
    assert missing == []
    assert (problem is None and problems == []) or any(problem in p for p in problems)


def test_missing_and_merge_rules():
    missing, _ = booking.validate(BookingDraft(city="Pune"), NOW, TZ)
    assert missing == ["restaurant", "date", "time", "number of guests", "name for the booking"]
    d = booking.merge(
        draft(restaurant_id="osm:node/1"),
        BookingExtraction(intent="change_details", ready_to_book=False, time="21:00"),
    )
    assert d.time == "21:00" and d.restaurant_id == "osm:node/1" and d.guest_name == "Asha"
    d = booking.merge(
        d,
        BookingExtraction(
            intent="change_details", ready_to_book=False, restaurant_name="Other Place"
        ),
    )
    assert d.restaurant_id is None
    assert booking.merge(d, BookingExtraction(intent="abandon", ready_to_book=False)) == (
        BookingDraft()
    )


# ---------- workflow through the chat endpoint ----------


async def all_proposals():
    async with get_sessionmaker()() as s:
        return list((await s.execute(select(ActionProposal))).scalars())


async def test_details_collected_across_turns_then_proposed(client, guest, fake):
    fake.triage = RESTAURANT
    fake.extractions = [
        BookingExtraction(
            intent="book",
            ready_to_book=False,
            restaurant_name="Pal Dhaba",
            city="Chandigarh",
            party_size=4,
        ),
        BookingExtraction(
            intent="book", ready_to_book=True, date="2026-12-20", time="20:00", guest_name="Asha"
        ),
    ]
    cid = await new_conversation(client)
    _, first = await send(client, cid, "Table for 4 at Pal Dhaba in Chandigarh")
    system = fake.chat_calls()[0].messages[0].content
    assert "Still needed: date, time, name for the booking" in system
    assert not [e for e, _ in first if e == "block"]

    _, second = await send(client, cid, "Saturday the 20th at 8pm, name Asha. Book it.")
    card = next(d["block"] for e, d in second if e == "block")
    assert card["type"] == "action_proposal"
    [p] = await all_proposals()
    assert p.args == {
        "restaurant_name": "Pal Dhaba",
        "restaurant_id": None,
        "city": "Chandigarh",
        "date": "2026-12-20",
        "time": "20:00:00",
        "party_size": 4,
        "guest_name": "Asha",
        "special_requests": None,
    }


async def test_invalid_details_are_not_proposed(client, guest, fake):
    fake.triage = RESTAURANT
    fake.extraction = BookingExtraction(
        intent="book",
        ready_to_book=True,
        **draft(date="2020-01-01").model_dump(exclude={"restaurant_id", "special_requests"}),
    )
    cid = await new_conversation(client)
    _, events = await send(client, cid, "book it for 2020")
    assert not [e for e, _ in events if e == "block"] and await all_proposals() == []
    system = fake.chat_calls()[0].messages[0].content
    assert "already passed" in system and "must be completed first" in system


async def test_not_ready_means_no_proposal_even_when_complete(client, guest, fake):
    fake.triage = RESTAURANT
    fake.extraction = BookingExtraction(
        intent="browse",
        ready_to_book=False,
        **draft(date="2026-12-20").model_dump(exclude={"restaurant_id", "special_requests"}),
    )
    cid = await new_conversation(client)
    await send(client, cid, "what's Pal Dhaba like?")
    assert await all_proposals() == []


async def test_extraction_failure_still_answers(client, guest, fake):
    fake.triage = RESTAURANT
    fake.extractions = [RuntimeError("bad json")]
    fake.reply = "Which city?"
    cid = await new_conversation(client)
    _, events = await send(client, cid, "find me a table")
    msg = next(d for e, d in events if e == "assistant_message")["message"]
    assert msg["status"] == "complete" and msg["content"] == "Which city?"


async def test_search_card_in_restaurant_domain(client, guest, fake, registry, monkeypatch):
    from app.llm.types import ToolCall

    tool = registry.get("search_restaurants")
    monkeypatch.setattr(
        tool, "_source", OverpassSource(http(lambda r: httpx.Response(200, json=OVERPASS)))
    )
    monkeypatch.setattr(tool, "_geocoder", geocoder())
    fake.triage = RESTAURANT
    fake.script = [
        [ToolCall("s", "search_restaurants", {"location": "Chandigarh"})],
        "Two options.",
    ]
    cid = await new_conversation(client)
    _, events = await send(client, cid, "restaurants near me in Chandigarh")
    card = next(d["block"] for e, d in events if e == "block")
    assert card["type"] == "restaurants" and len(card["restaurants"]) == 2
    assert card["source"] == "OpenStreetMap contributors"
