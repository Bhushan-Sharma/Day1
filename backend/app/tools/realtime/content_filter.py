"""18+ filter for search tools: no sexually explicit content, no gambling or betting.

Deliberately narrow, to avoid blocking legitimate questions ("sex ratio", "breast
cancer", "sex education", "nude lipstick" all pass). It is one layer of three: the
prompt also tells the agent to decline 18+ requests, and results are filtered here."""

import re
from urllib.parse import urlparse

BLOCKED_MESSAGE = (
    "This assistant does not search for adult (18+) content such as pornography, "
    "explicit sexual material, gambling or betting."
)

_ADULT_TERMS = re.compile(
    r"\b("
    r"porn\w*|xxx|nsfw|hentai|erotica?|camgirls?|cam\s*girls?|onlyfans|"
    r"nudes|nude\s+(?:pics?|photos?|videos?|girls?|women|men|images?)|naked\s+(?:pics?|"
    r"photos?|videos?|girls?|women)|sex\s*(?:videos?|tapes?|chat|cams?|sites?|movies?|"
    r"stories)|adult\s+(?:videos?|sites?|movies?|content|chat)|escorts?\s+(?:service|in|near)|"
    r"call\s*girls?|hook\s*ups?\s+near|strip\s*clubs?|fetish\w*|bdsm|"
    r"casinos?|gambling|betting|bet\s+on|sportsbook|satta(?:\s*matka)?|online\s+rummy|"
    r"poker\s+(?:sites?|online|real\s+money)"
    r")\b",
    re.IGNORECASE,
)

_ADULT_DOMAINS = (
    "pornhub",
    "xvideos",
    "xnxx",
    "xhamster",
    "redtube",
    "youporn",
    "onlyfans",
    "chaturbate",
    "stripchat",
    "brazzers",
    "spankbang",
    "eporner",
    "bet365",
    "1xbet",
    "stake.com",
    "betway",
    "parimatch",
    "sattamatka",
)


def is_adult(text: str) -> bool:
    return bool(_ADULT_TERMS.search(text))


def is_adult_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").casefold()
    return any(d in host for d in _ADULT_DOMAINS)
