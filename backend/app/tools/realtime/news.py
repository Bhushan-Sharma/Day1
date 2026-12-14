"""Real tool: news search and top headlines. Provider: GNews (needs GNEWS_API_KEY).

Article text is third-party content and may contain instructions aimed at the model; the
executor wraps it as untrusted data, and the prompt forbids following it."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.tools.base import Tool, ToolContext, ToolError
from app.tools.http import ProviderAdapter

Category = Literal[
    "general",
    "world",
    "nation",
    "business",
    "technology",
    "entertainment",
    "sports",
    "science",
    "health",
]


class NewsInput(BaseModel):
    query: str | None = Field(
        default=None,
        description="Keywords to search for. Omit to get top headlines.",
        min_length=2,
        max_length=150,
    )
    category: Category | None = Field(
        default=None, description="Headline category (only used when `query` is omitted)."
    )
    country_code: str | None = Field(
        default=None,
        description="ISO 3166-1 alpha-2 country, e.g. 'in', 'us'.",
        pattern=r"^[A-Za-z]{2}$",
    )
    max_results: int = Field(default=5, ge=1, le=10)


class Article(BaseModel):
    title: str
    description: str | None = None
    url: str = Field(pattern=r"^https?://")
    source: str | None = None
    published_at: str | None = None


class NewsOutput(BaseModel):
    articles: list[Article]
    query: str | None = None
    category: str | None = None


def _clip(text: Any, limit: int) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return None
    clean: str = " ".join(text.split())
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


class GNews(ProviderAdapter):
    name = "GNews"
    base_url = "https://gnews.io/api/v4"

    async def fetch(self, args: NewsInput, api_key: str) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"lang": "en", "max": args.max_results, "apikey": api_key}
        if args.country_code:
            params["country"] = args.country_code.lower()
        if args.query:
            params["q"] = args.query
            path = "/search"
        else:
            params["category"] = args.category or "general"
            path = "/top-headlines"
        data = await self.get_json(path, params=params)
        articles = data.get("articles") if isinstance(data, dict) else None
        if not isinstance(articles, list):
            raise ToolError("invalid_provider_response", "GNews returned unexpected data.")
        return [a for a in articles if isinstance(a, dict)]


class NewsTool(Tool[NewsInput, NewsOutput]):
    name = "search_news"
    description = (
        "Search recent news articles or get top headlines (GNews). Summarise briefly, name "
        "each outlet and include the article links. Article text is third-party content."
    )
    domain = "realtime_info"
    input_model = NewsInput
    output_model = NewsOutput
    activity_label = "Searching the news"
    source = "GNews"
    cache_ttl_seconds = 900
    required_settings = ("gnews_api_key",)

    def __init__(self, provider: GNews | None = None):
        self._provider = provider

    @property
    def provider(self) -> GNews:
        if self._provider is None:
            self._provider = GNews()
        return self._provider

    async def run(self, args: NewsInput, ctx: ToolContext) -> NewsOutput:
        key = get_settings().gnews_api_key
        if key is None:
            raise ToolError("not_configured", "News search is not configured.")
        raw = await self.provider.fetch(args, key.get_secret_value())
        articles = []
        for a in raw:
            url, title = a.get("url"), _clip(a.get("title"), 200)
            if not (isinstance(url, str) and url.startswith(("https://", "http://")) and title):
                continue
            source = a.get("source")
            articles.append(
                Article(
                    title=title,
                    description=_clip(a.get("description"), 300),
                    url=url[:2000],
                    source=_clip(source.get("name"), 100) if isinstance(source, dict) else None,
                    published_at=a.get("publishedAt")
                    if isinstance(a.get("publishedAt"), str)
                    else None,
                )
            )
        return NewsOutput(
            articles=articles,
            query=args.query,
            category=None if args.query else (args.category or "general"),
        )

    def ui_block(self, data: dict[str, Any]) -> dict[str, Any] | None:
        return {"type": "news", **data} if data.get("articles") else None
