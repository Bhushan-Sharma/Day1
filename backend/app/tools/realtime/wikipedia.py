"""Real tool: read one section of an English Wikipedia article (tables included).

Only en.wikipedia.org is ever contacted, so the model cannot make the server fetch
arbitrary URLs. Article text is third-party content: the executor labels it untrusted."""

from html.parser import HTMLParser
from typing import Any, ClassVar

from pydantic import BaseModel, Field

from app.tools.base import Tool, ToolContext, ToolError
from app.tools.http import ProviderAdapter
from app.tools.realtime.content_filter import BLOCKED_MESSAGE, is_adult

MAX_CHARS = 5000


class _Text(HTMLParser):
    """HTML -> readable text. Table cells become 'a | b', rows become lines; references,
    styles and edit links are dropped."""

    _SKIP: ClassVar[frozenset[str]] = frozenset({"style", "script", "sup"})

    def __init__(self) -> None:
        super().__init__()
        self.out: list[str] = []
        self._skip = 0
        self._cell = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = dict(attrs).get("class") or ""
        if tag in self._SKIP or "mw-editsection" in classes or "reference" in classes:
            self._skip += 1
        elif tag in ("tr", "p", "li", "h2", "h3", "h4", "br", "div"):
            self.out.append("\n")
            self._cell = False
        elif tag in ("td", "th"):
            if self._cell:
                self.out.append(" | ")
            self._cell = True

    def handle_endtag(self, tag: str) -> None:
        if (tag in self._SKIP or tag == "span") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.out.append(data)

    def text(self) -> str:
        lines = (" ".join(line.split()) for line in "".join(self.out).splitlines())
        return "\n".join(line for line in lines if line)


def html_to_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    return parser.text()


class Wikipedia(ProviderAdapter):
    name = "Wikipedia"
    base_url = "https://en.wikipedia.org"

    async def parse(self, **params: Any) -> dict[str, Any]:
        data = await self.get_json(
            "/w/api.php",
            params={"action": "parse", "format": "json", "redirects": 1, **params},
            request_timeout=15,
        )
        if not isinstance(data, dict):
            raise ToolError("invalid_provider_response", "Wikipedia returned unexpected data.")
        if "error" in data:
            raise ToolError("article_not_found", "No Wikipedia article with that title.")
        parsed = data.get("parse")
        if not isinstance(parsed, dict):
            raise ToolError("invalid_provider_response", "Wikipedia returned unexpected data.")
        return parsed


class ReadWikipediaInput(BaseModel):
    title: str = Field(
        description="Exact article title from web_search results, e.g. 'Kangra Airport'.",
        min_length=1,
        max_length=200,
    )
    section: str | None = Field(
        default=None,
        description="Section heading to read, e.g. 'Airlines and destinations'. Omit to get "
        "the introduction and the list of sections.",
        max_length=120,
    )


class ReadWikipediaOutput(BaseModel):
    title: str
    url: str
    section: str | None
    text: str
    sections: list[str]
    truncated: bool
    note: str = (
        "Encyclopedia content edited by volunteers; can be out of date. Not live data "
        "(no current schedules, prices or availability)."
    )


class ReadWikipediaTool(Tool[ReadWikipediaInput, ReadWikipediaOutput]):
    name = "read_wikipedia_article"
    description = (
        "Read the introduction or one section (tables included) of an English Wikipedia "
        "article, e.g. title='Kangra Airport', section='Airlines and destinations'. Use "
        "after web_search to get details a snippet does not show. Not live data."
    )
    domain = "realtime_info"
    input_model = ReadWikipediaInput
    output_model = ReadWikipediaOutput
    activity_label = "Reading Wikipedia"
    source = "Wikipedia"
    timeout_seconds = 25.0
    max_attempts = 2
    cache_ttl_seconds = 6 * 3600

    def __init__(self, provider: Wikipedia | None = None):
        self._provider = provider

    async def run(self, args: ReadWikipediaInput, ctx: ToolContext) -> ReadWikipediaOutput:
        if is_adult(args.title):
            raise ToolError("adult_content_blocked", BLOCKED_MESSAGE)
        wiki = self._provider or Wikipedia()
        meta = await wiki.parse(page=args.title, prop="sections")
        title = str(meta.get("title") or args.title)
        sections = [s for s in meta.get("sections") or [] if isinstance(s, dict) and s.get("line")]
        names = [html_to_text(str(s["line"])) for s in sections]
        index, chosen = "0", None
        if args.section:
            wanted = args.section.casefold()
            match = next(
                (s for s, n in zip(sections, names, strict=True) if wanted in n.casefold()), None
            )
            if match is None:
                raise ToolError(
                    "section_not_found",
                    f"No section like {args.section!r}. Sections: {', '.join(names[:25])}",
                )
            index, chosen = str(match.get("index")), html_to_text(str(match["line"]))
        page = await wiki.parse(page=title, prop="text", section=index, disabletoc=1)
        html = (page.get("text") or {}).get("*", "")
        text = html_to_text(html if isinstance(html, str) else "")
        return ReadWikipediaOutput(
            title=title,
            url="https://en.wikipedia.org/wiki/" + title.replace(" ", "_"),
            section=chosen,
            text=text[:MAX_CHARS],
            sections=names[:40],
            truncated=len(text) > MAX_CHARS,
        )
