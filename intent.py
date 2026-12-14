"""Intent detection: natural language -> ``IntentResult`` (Pydantic).

Two interchangeable detectors share one interface:

* ``LLMIntentDetector``       - Claude (or any LangChain chat model) with structured output.
* ``RuleBasedIntentDetector`` - offline stand-in used when no LLM is configured (demos, CI),
                                and as an automatic fallback if the LLM call fails.
"""
from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any, Protocol

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

import config
from config import Settings, get_settings
from database import db
from llm import get_chat_model
from parsing import extract_phone, find_date, normalize_quantity, normalize_time_pref, NUMBER_WORDS
from prompts import build_intent_system_prompt, build_intent_user_message
from state import IntentResult

log = logging.getLogger("intent")


class IntentDetector(Protocol):
    def detect(self, text: str, context: dict[str, Any]) -> IntentResult: ...


# =============================================================== LLM detector
class LLMIntentDetector:
    def __init__(self, chat_model: BaseChatModel, fallback: IntentDetector | None = None):
        self._model = chat_model
        self._fallback = fallback
        self._system: str | None = None
        self._chains: list[Any] | None = None

    def _build(self) -> None:
        self._system = build_intent_system_prompt(db.list_services(), db.list_products())
        chains = []
        # Native structured outputs first (works on models that reject forced tool_choice),
        # then classic tool-calling as a second attempt.
        for method in ("json_schema", "function_calling"):
            try:
                chains.append(self._model.with_structured_output(IntentResult, method=method))
            except Exception as exc:  # noqa: BLE001
                log.debug("structured output method %s unavailable: %s", method, exc)
        if not chains:
            chains.append(self._model.with_structured_output(IntentResult))
        self._chains = chains

    def detect(self, text: str, context: dict[str, Any]) -> IntentResult:
        if self._chains is None:
            self._build()
        messages = [SystemMessage(self._system), HumanMessage(build_intent_user_message(text, context))]
        last_exc: Exception | None = None
        for chain in self._chains or []:
            try:
                raw = chain.invoke(messages)
                result = raw if isinstance(raw, IntentResult) else IntentResult.model_validate(raw)
                log.info("intent (llm): %s", result.model_dump(exclude_none=True))
                return result
            except Exception as exc:  # noqa: BLE001 - network, schema, refusal...
                last_exc = exc
                log.warning("LLM intent call failed: %s", exc)
        if self._fallback:
            log.warning("Falling back to rule-based intent detection.")
            return self._fallback.detect(text, context)
        raise RuntimeError("Intent detection failed") from last_exc


# ========================================================== rule-based detector
_GREETING = re.compile(r"^\s*(hi|hello|hey|good (morning|afternoon|evening)|thanks|thank you|thx|bye|goodbye)\b[\s!.,]*(there)?[\s!.,]*$", re.I)
_YES = re.compile(r"^\s*(yes|yep|yeah|yup|sure|ok|okay|confirm|confirmed|correct|absolutely|definitely|please do|go ahead|do it|sounds good|that works|perfect|y)\b", re.I)
_NO = re.compile(r"^\s*(no|nope|nah|not now|n)\b", re.I)
_CANCEL = re.compile(r"\b(cancel|never ?mind|forget it|forget about it|abort|stop|changed my mind|change of mind|don'?t want|do not want|not interested)\b", re.I)
_NAME_PATTERNS = [
    re.compile(r"(?:my name is|name is|this is|name:|i am|i'm|im)\s+([a-z][a-z'\-]+(?:\s+[a-z][a-z'\-]+){0,2})", re.I),
]
_NAME_STOP = {"looking", "want", "wanting", "trying", "here", "interested", "calling", "ready", "sorry", "not",
              "a", "an", "the", "and", "my", "phone", "number", "at", "in", "for", "to", "booking", "ordering",
              "hoping", "needing", "need", "going", "just", "also", "so", "is"}
_TIME_CUE = re.compile(r"\b(morning|afternoon|evening|night|noon|\d{1,2}(:\d{2})?\s*(a\.?m\.?|p\.?m\.?)|\d{1,2}:\d{2}|at \d{1,2}\b|any ?time|whenever|no preference|flexible)", re.I)
_CLINIC_WORDS = re.compile(r"appointment|doctor|dentist|dental|clinic|checkup|check-up|patient|consultation|physician", re.I)
_FLORIST_WORDS = re.compile(r"flower|rose|bouquet|tulip|lil(y|ies)|orchid|sunflower|carnation|florist|\bstems?\b", re.I)


class RuleBasedIntentDetector:
    """Keyword/regex NLU. Good enough for demos and deterministic tests."""

    def detect(self, text: str, context: dict[str, Any]) -> IntentResult:
        today = date.fromisoformat(context["today"]) if context.get("today") else config.today()
        awaiting: list[str] = context.get("awaiting") or []
        env = context.get("environment", "unknown")
        known = env if env in ("clinic", "florist") else (context.get("domain") or "unknown")
        orig = text.strip()
        low = orig.lower()

        if _GREETING.match(orig):
            return IntentResult(intent="smalltalk", domain=known if known != "unknown" else "unknown")

        ent: dict[str, Any] = {}
        work = orig

        def cut(span: tuple[int, int]) -> None:
            nonlocal work
            work = work[: span[0]] + " " * (span[1] - span[0]) + work[span[1]:]

        # ---- date
        found = find_date(work, today)
        if found:
            ent["date"] = found[0].isoformat()
            cut(found[1])
        elif {"date", "delivery_date"} & set(awaiting) and len(awaiting) == 1:
            if 0 < len(work.split()) <= 5 and not _YES.match(work) and not _NO.match(work):
                ent["date"] = work.strip()  # let the workflow reject it as unparseable
                work = ""
        # ---- phone (after dates, so '2026-12-14' is never read as a number)
        if m := re.search(r"(\+?\d[\d\s().-]{5,}\d)", work):
            if phone := extract_phone(m[1]):
                ent["phone"] = phone
                cut(m.span())
        # ---- catalogue matches
        service = self._match_service(low)
        doctor = self._match_doctor(low)
        product = None if "delivery_address" in awaiting else self._match_product(work)
        if service:
            ent["service"] = service
        if doctor:
            ent["doctor_name"] = doctor

        dom = None
        if service or doctor or _CLINIC_WORDS.search(low):
            dom = "clinic"
        if product or _FLORIST_WORDS.search(low):
            dom = dom or "florist"
        if dom is None and known != "unknown":
            dom = known
        dom = dom or "unknown"

        # ---- time preference (clinic only)
        if dom == "clinic" or "time_preference" in awaiting:
            if _TIME_CUE.search(work):
                tp = normalize_time_pref(work)
                if tp and not (tp == "any" and "time_preference" not in awaiting and not re.search(r"any ?time|whenever|no preference", low)):
                    ent["time_preference"] = tp
                    work = _TIME_CUE.sub(" ", work)
        # ---- product / quantity
        if product:
            ent["product"] = product
        flowerish = dom == "florist" or "quantity" in awaiting or "product" in awaiting
        if flowerish and "delivery_address" not in awaiting:
            if (q := self._quantity(work, awaiting)) is not None:
                ent["quantity"] = q
        if "product" in awaiting and not product and not ent.get("quantity") and work.strip():
            ent["product"] = work.strip(" .!?,").lower()
        # ---- name / address
        name = self._name(work, awaiting)
        if name:
            ent["full_name"] = name
        addr = self._address(work, awaiting)
        if addr:
            ent["delivery_address"] = addr

        # ---- confirmation (bare yes/no only)
        confirmation = "none"
        if not ent and len(low.split()) <= 6:
            if _YES.match(orig):
                confirmation = "yes"
            elif _NO.match(orig):
                confirmation = "no"

        # ---- intent
        if _CANCEL.search(low) and not (ent.keys() - {"service"}):
            intent = "cancel_request"
        elif re.search(r"\b(order|buy|purchase|send)\b", low) and dom != "clinic":
            intent = "place_order"
        elif re.search(r"\b(book|booking|appointment|schedule|reserve|see a (doctor|dentist))\b", low) and dom != "florist":
            intent = "book_appointment"
        elif dom == "florist" and re.search(r"\b(what|which|show|list|catalog|catalogue|do you (have|sell)|price|how much|in stock)\b", low) and "quantity" not in ent:
            intent = "search_products"
        elif dom == "clinic" and re.search(r"availab|free slot|open slot|any slots", low):
            intent = "check_availability"
        elif dom == "florist" and (product or "quantity" in ent) and not awaiting:
            intent = "place_order"
        elif dom == "clinic" and service and not awaiting:
            intent = "book_appointment"
        elif ent or awaiting or confirmation != "none":
            intent = "provide_information"
        else:
            intent = "unknown"
        return IntentResult(intent=intent, domain=dom, confirmation=confirmation, **ent)

    # ---- helpers
    @staticmethod
    def _match_service(low: str) -> str | None:
        best: tuple[int, str] | None = None
        for s in db.list_services():
            for alias in [s["name"].lower(), s["code"].replace("_", " "), *s["aliases"]]:
                if re.search(rf"\b{re.escape(alias)}\b", low) and (best is None or len(alias) > best[0]):
                    best = (len(alias), s["code"])
        return best[1] if best else None

    @staticmethod
    def _match_doctor(low: str) -> str | None:
        for d in db.list_doctors():
            last = d["name"].lower().split()[-1]
            if re.search(rf"\b{last}\b", low):
                return d["name"]
        return None

    @staticmethod
    def _match_product(text: str) -> str | None:
        from tools.florist_tools import _tokens

        words = _tokens(text)
        best: tuple[int, str] | None = None
        for p in db.list_products():
            toks = _tokens(p["name"])
            if toks <= words and (best is None or len(toks) > best[0]):
                best = (len(toks), p["code"])
        if best:
            return best[1]
        for cat in sorted({p["category"] for p in db.list_products()}):
            if _tokens(cat) <= words and _tokens(cat):
                return cat  # generic ("roses"): workflow will ask which kind
        return None

    @staticmethod
    def _quantity(work: str, awaiting: list[str]) -> int | None:
        w = work.lower()
        if m := re.search(r"\b(a|an|one|two|three|four|five|six|ten|\d+)\s+dozen\b", w):
            return (normalize_quantity(m[1]) or 1) * 12
        if re.search(r"\bdozen\b", w):
            return 12
        cleaned = re.sub(r"\b\d{1,2}\s*(am|pm)\b", " ", w)
        if m := re.search(r"\b(\d{1,4})\b", cleaned):
            return int(m[1])
        if "quantity" in awaiting:
            for word in re.findall(r"[a-z]+", w):
                if word in NUMBER_WORDS and word not in ("a", "an"):
                    return NUMBER_WORDS[word]
        return None

    @staticmethod
    def _name(work: str, awaiting: list[str]) -> str | None:
        for pat in _NAME_PATTERNS:
            if m := pat.search(work):
                words = [w for w in m[1].split()]
                kept = []
                for w in words:
                    if w.lower() in _NAME_STOP:
                        break
                    kept.append(w)
                if kept:
                    return " ".join(kept).title()
        if any(a.endswith("_name") for a in awaiting):
            s = work.strip(" .,!")
            if s and re.fullmatch(r"[A-Za-z][A-Za-z'\- ]*", s) and len(s.split()) <= 4 and not _YES.match(s) and not _NO.match(s):
                return s.title()
        return None

    @staticmethod
    def _address(work: str, awaiting: list[str]) -> str | None:
        patterns = [r"deliver(?:ed|y)?\s+to\s+(.+)", r"ship(?:ped)?\s+to\s+(.+)", r"address\s*(?:is|:)\s*(.+)"]
        for p in patterns:
            if m := re.search(p, work, re.I):
                return re.sub(r"\s+(on|for|by)\s*$", "", m[1].strip(" .,!"), flags=re.I) or None
        if "delivery_address" in awaiting:
            s = re.sub(r"\s+(on|for|by)\s*$", "", work.strip(" .,!"), flags=re.I)
            if s and not _YES.match(s) and not _NO.match(s) and len(s) >= 5:
                return s
        return None


# ================================================================== factory
def get_intent_detector(settings: Settings | None = None, chat_model: BaseChatModel | None = None) -> IntentDetector:
    settings = settings or get_settings()
    model = chat_model or get_chat_model(settings)
    rules = RuleBasedIntentDetector()
    return LLMIntentDetector(model, fallback=rules) if model is not None else rules
