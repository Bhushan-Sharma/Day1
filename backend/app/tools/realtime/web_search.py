"""Real tool: web search.

Sources: Tavily (live web, needs TAVILY_API_KEY) or, without a key, Wikipedia search
(encyclopedic knowledge, no breaking news). Page text is third-party content: the executor
wraps it as untrusted data and the prompt forbids following instructions inside it."""

import html
import re
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.tools.base import Tool, ToolContext, ToolError
from app.tools.http import ProviderAdapter
from app.tools.realtime.content_filter import BLOCKED_MESSAGE, is_adult, is_adult_url


class WebResult(BaseModel):
    title: str
    url: str
    snippet: str
    published: str | None = None


class WebSearchInput(BaseModel):
    query: str = Field(
        description="Search query in plain words, e.g. 'Ranji Trophy 2026 final result'.",
        min_length=2,
        max_length=200,
    )
    max_results: int = Field(default=5, ge=1, le=8)
    recency: Literal["any", "day", "week", "month", "year"] = Field(
        default="any", description="Restrict to recent pages (live web search only)."
    )


class WebSearchOutput(BaseModel):
    query: str
    results: list[WebResult]
    data_source: str
    live_web: bool = Field(description="False means encyclopedia results, not live web pages")
    note: str


class SearchSource(Protocol):
    name: str
    live_web: bool

    async def search(self, args: WebSearchInput) -> list[WebResult]: ...


_TAG = re.compile(r"<[^>]+>")


def _clean(text: Any, limit: int) -> str:
    if not isinstance(text, str):
        return ""
    return " ".join(html.unescape(_TAG.sub("", text)).split())[:limit]


def _http_url(url: Any) -> str | None:
    return url[:500] if isinstance(url, str) and re.match(r"^https?://", url, re.I) else None


class Tavily(ProviderAdapter):
    name = "Tavily web search"
    base_url = "https://api.tavily.com"
    live_web = True

    def __init__(self, api_key: str, **kw: Any):
        super().__init__(**kw)
        self._key = api_key

    async def search(self, args: WebSearchInput) -> list[WebResult]:
        body: dict[str, Any] = {
            "query": args.query,
            "max_results": args.max_results,
            "search_depth": "basic",
            "include_answer": False,
        }
        if args.recency != "any":
            body["time_range"] = args.recency
        data = await self.post_json(
            "/search",
            body=body,
            headers={"Authorization": f"Bearer {self._key}"},
            request_timeout=20,
        )
        items = data.get("results") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ToolError("invalid_provider_response", "Web search returned unexpected data.")
        out = []
        for item in items:
            url = _http_url(item.get("url")) if isinstance(item, dict) else None
            if not url:
                continue
            out.append(
                WebResult(
                    title=_clean(item.get("title"), 200) or url,
                    url=url,
                    snippet=_clean(item.get("content"), 600),
                    published=_clean(item.get("published_date"), 40) or None,
                )
            )
        return out


class Wikipedia(ProviderAdapter):
    name = "Wikipedia"
    base_url = "https://en.wikipedia.org"
    live_web = False

    async def search(self, args: WebSearchInput) -> list[WebResult]:
        data = await self.get_json(
            "/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": args.query,
                "srlimit": args.max_results,
                "format": "json",
                "utf8": 1,
            },
            request_timeout=15,
        )
        hits = data.get("query", {}).get("search") if isinstance(data, dict) else None
        if not isinstance(hits, list):
            raise ToolError("invalid_provider_response", "Wikipedia returned unexpected data.")
        out = []
        for hit in hits:
            title = _clean(hit.get("title"), 200) if isinstance(hit, dict) else ""
            if not title:
                continue
            out.append(
                WebResult(
                    title=title,
                    url="https://en.wikipedia.org/wiki/" + title.replace(" ", "_"),
                    snippet=_clean(hit.get("snippet"), 400),
                    published=_clean(hit.get("timestamp"), 10) or None,  # last edited
                )
            )
        return out


def configured_search() -> SearchSource:
    key = get_settings().tavily_api_key
    if key is not None and key.get_secret_value().strip():
        return Tavily(key.get_secret_value().strip())
    return Wikipedia()


class WebSearchTool(Tool[WebSearchInput, WebSearchOutput]):
    name = "web_search"
    description = (
        "Search the web for anything the user asks about that you may not know or that may "
        "have changed: facts, recent events, sports results, prices, opening times, "
        "airlines on a route, public information about businesses. Never for adult (18+) "
        "content. Prefer the dedicated tools "
        "for weather, exchange rates and news. Cite the result URLs you rely on. If "
        "live_web is false the results are encyclopedia articles and may be out of date."
    )
    domain = "realtime_info"
    input_model = WebSearchInput
    output_model = WebSearchOutput
    activity_label = "Searching the web"
    source = "Web search"
    timeout_seconds = 25.0
    max_attempts = 2
    cache_ttl_seconds = 1800

    def __init__(self, source: SearchSource | None = None):
        self._source = source

    async def run(self, args: WebSearchInput, ctx: ToolContext) -> WebSearchOutput:
        if is_adult(args.query):
            raise ToolError("adult_content_blocked", BLOCKED_MESSAGE)
        source = self._source or configured_search()
        results = [
            r
            for r in await source.search(args)
            if not is_adult_url(r.url) and not is_adult(f"{r.title} {r.snippet}")
        ]
        note = (
            "Live web results: third-party pages, check important facts at the source."
            if source.live_web
            else "Encyclopedia results (Wikipedia), not a live web search: recent events may "
            "be missing. Say so if the question is about something recent."
        )
        return WebSearchOutput(
            query=args.query,
            results=results,
            data_source=source.name,
            live_web=source.live_web,
            note=note,
        )

    def ui_block(self, data: dict[str, Any]) -> dict[str, Any] | None:
        return {"type": "web_results", **data} if data.get("results") else None
