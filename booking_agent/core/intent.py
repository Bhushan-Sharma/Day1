"""Intent Classifier.

A fast, deterministic first pass that produces an *advisory* hint for the LLM:
the likely intent and which business the message points to. It never selects
tools by itself. The runtime environment stays authoritative, and when the
signal is weak (e.g. "I want to book an appointment" - could be either business)
the hint says so, so the LLM asks a clarifying question instead of guessing.

Words such as "booking", "order" or "appointment" are treated as *weak*
signals because they mean different things in each business.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

from .guards import is_explicit_confirmation

_STRONG = {
    "clinic": [
        r"\bdoctor", r"\bdr\.?\s", r"\bclinic", r"\bpatient", r"\bphysician", r"\bpediatric",
        r"\bdermatolog", r"\bcheck-?up", r"\bconsultation", r"\bphysical\b", r"\bgp\b",
        r"\bsymptom", r"\bsick\b", r"\brash\b", r"\bskin\b", r"\bapt-[a-z0-9]+",
    ],
    "flourish": [
        r"\bflourish", r"\bclass(es)?\b", r"\bworkshop", r"\bseats?\b", r"\bcooking",
        r"\byoga\b", r"\bpottery", r"\bwatercolou?r", r"\bsourdough", r"\bpasta\b",
        r"\binstructor", r"\bfl-[a-z0-9]+",
    ],
}
_WEAK = {
    "clinic": [r"\bappointment"],
    "flourish": [r"\border\b", r"\bsession\b"],
}
_INTENTS = [
    ("check_status", r"\b(status|my (booking|appointment|order)|apt-[a-z0-9]+|fl-[a-z0-9]+)\b"),
    ("cancel_flow", r"\b(cancel|never ?mind|forget it|stop|start over)\b"),
    ("change_request", r"\b(change|instead|actually|switch|different|rather)\b"),
    ("browse", r"\b(show|list|what|which|any|available|availability|options|when)\b"),
    ("book", r"\b(book|booking|reserve|reservation|schedule|sign (me )?up|register|enrol|enroll|order|appointment|seat)\b"),
]


@dataclass
class IntentResult:
    intent: str  # book | browse | check_status | cancel_flow | change_request | confirm | provide_info
    business_hint: Optional[str]  # clinic | flourish | None (unclear)
    confidence: float
    signals: Dict[str, List[str]] = field(default_factory=dict)
    note: str = ""

    def to_dict(self) -> Dict:
        return asdict(self)


class IntentClassifier:
    def classify(self, message: str, active_environment: Optional[str] = None) -> IntentResult:
        text = message.lower()
        scores: Dict[str, float] = {}
        signals: Dict[str, List[str]] = {}
        for env in ("clinic", "flourish"):
            hits_strong = [p for p in _STRONG[env] if re.search(p, text)]
            hits_weak = [p for p in _WEAK[env] if re.search(p, text)]
            scores[env] = len(hits_strong) * 1.0 + len(hits_weak) * 0.3
            if hits_strong or hits_weak:
                signals[env] = [re.sub(r"\\b|\\s|\(|\)|\?|\.", "", p) for p in hits_strong + hits_weak]

        intent = "provide_info"
        if is_explicit_confirmation(message):
            intent = "confirm"
        else:
            for name, pattern in _INTENTS:
                if re.search(pattern, text):
                    intent = name
                    break

        business: Optional[str] = None
        confidence = 0.0
        clinic, flourish = scores["clinic"], scores["flourish"]
        if max(clinic, flourish) >= 1.0 and abs(clinic - flourish) >= 1.0:
            business = "clinic" if clinic > flourish else "flourish"
            confidence = min(0.95, 0.6 + 0.1 * abs(clinic - flourish))
        elif max(clinic, flourish) > 0:
            confidence = 0.3

        note = ""
        if business is None and intent in ("book", "browse") and max(clinic, flourish) < 1.0:
            note = "Business is ambiguous from wording alone."
        if active_environment and business and business != active_environment:
            note = (
                f"Message appears to concern '{business}' but the active environment is "
                f"'{active_environment}'."
            )
        return IntentResult(intent, business, round(confidence, 2), signals, note)
