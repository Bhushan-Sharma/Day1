"""Research tools for every topic, and the 18+ filter."""

from datetime import UTC, datetime

import httpx
import pytest

from app.tools.base import ToolContext, ToolError
from app.tools.realtime.content_filter import is_adult, is_adult_url
from app.tools.realtime.web_search import WebResult, WebSearchInput, WebSearchTool
from app.tools.realtime.wikipedia import ReadWikipediaInput, ReadWikipediaTool, Wikipedia

CTX = ToolContext(None, None, "Asia/Kolkata", datetime(2026, 12, 11, 8, 30, tzinfo=UTC))


@pytest.mark.parametrize(
    "text",
    [
        "free porn videos",
        "xxx movies",
        "nude pics of actresses",
        "best online casino",
        "satta matka result",
        "escort service in delhi",
        "betting tips IPL",
        "onlyfans leaks",
    ],
)
def test_adult_queries_are_blocked(text):
    assert is_adult(text)


@pytest.mark.parametrize(
    "text",
    [
        "sex ratio in Haryana",
        "breast cancer symptoms",
        "sex education for teenagers",
        "nude lipstick shades",
        "Essex county cricket",
        "flights Kangra to Delhi",
        "Middlesex university",
    ],
)
def test_ordinary_queries_pass(text):
    assert not is_adult(text)


class _Results:
    name = "Test search"
    live_web = True

    def __init__(self, results):
        self.results = results

    async def search(self, args):
        return self.results


async def test_web_search_refuses_adult_queries_and_drops_adult_results():
    with pytest.raises(ToolError) as err:
        await WebSearchTool(_Results([])).run(WebSearchInput(query="porn sites"), CTX)
    assert err.value.code == "adult_content_blocked"

    source = _Results(
        [
            WebResult(
                title="Kangra Airport",
                url="https://en.wikipedia.org/wiki/Kangra_Airport",
                snippet="Domestic airport",
            ),
            WebResult(title="hot", url="https://www.xvideos.com/x", snippet="..."),
            WebResult(title="XXX deals", url="https://example.com", snippet="..."),
        ]
    )
    out = await WebSearchTool(source).run(WebSearchInput(query="Kangra airport"), CTX)
    assert [r.title for r in out.results] == ["Kangra Airport"]
    assert is_adult_url("https://m.pornhub.com/x") and not is_adult_url("https://airindia.com")


AIRLINES_HTML = """
<h2>Airlines and destinations<span class="mw-editsection">[edit]</span></h2>
<table class="wikitable"><tr><th>Airlines</th><th>Destinations</th></tr>
<tr><td>Alliance Air</td><td>Delhi, Shimla<sup class="reference">[3]</sup></td></tr>
<tr><td>IndiGo</td><td>Delhi</td></tr></table>
<style>.x{}</style>
"""


async def test_read_wikipedia_section_as_text():
    seen = []

    def handler(request: httpx.Request):
        seen.append(dict(request.url.params))
        if request.url.params.get("prop") == "sections":
            return httpx.Response(
                200,
                json={
                    "parse": {
                        "title": "Kangra Airport",
                        "sections": [
                            {"index": "1", "line": "History"},
                            {"index": "4", "line": "Airlines and destinations"},
                        ],
                    }
                },
            )
        return httpx.Response(
            200, json={"parse": {"title": "Kangra Airport", "text": {"*": AIRLINES_HTML}}}
        )

    wiki = Wikipedia(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    tool = ReadWikipediaTool(wiki)
    out = await tool.run(ReadWikipediaInput(title="Kangra Airport", section="airlines"), CTX)
    assert seen[-1]["section"] == "4" and seen[-1]["page"] == "Kangra Airport"
    assert out.section == "Airlines and destinations"
    assert "Alliance Air | Delhi, Shimla" in out.text and "IndiGo | Delhi" in out.text
    assert "[3]" not in out.text and "[edit]" not in out.text and ".x{}" not in out.text
    assert out.url == "https://en.wikipedia.org/wiki/Kangra_Airport"

    with pytest.raises(ToolError) as err:
        await tool.run(ReadWikipediaInput(title="Kangra Airport", section="Fares"), CTX)
    assert err.value.code == "section_not_found" and "Airlines and destinations" in str(err.value)

    with pytest.raises(ToolError):
        await tool.run(ReadWikipediaInput(title="xxx"), CTX)
