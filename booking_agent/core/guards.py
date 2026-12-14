"""Deterministic safety guards that do not depend on the LLM behaving.

The LLM is instructed to obtain confirmation, but the commit tools ALSO check,
in code, that the user's latest message is an explicit confirmation given
after the booking summary was shown.
"""
from __future__ import annotations

import re

_AFFIRMATIVE = re.compile(
    r"\b(yes|yeah|yep|yup|sure|confirm|confirmed|correct|go ahead|book it|do it|please do|"
    r"proceed|ok|okay|absolutely|that'?s right|sounds good|looks good|perfect)\b"
)
_NEGATIVE = re.compile(
    r"\b(no|nope|not|don'?t|do not|cancel|stop|wait|hold on|change|instead|actually|but|"
    r"different|another|wrong|never ?mind)\b|\?"
)


def is_explicit_confirmation(message: str) -> bool:
    """True only for an unambiguous "yes" with no hedging, change request or question."""
    text = message.strip().lower()
    if not text or len(text) > 120:
        return False
    return bool(_AFFIRMATIVE.search(text)) and not _NEGATIVE.search(text)
