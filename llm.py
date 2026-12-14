"""LLM connection. Provider is configurable; ``mock`` means "no LLM" (offline
rule-based intent detection, used for demos and CI)."""
from __future__ import annotations

import logging

from langchain_core.language_models.chat_models import BaseChatModel

from config import Settings, get_settings

log = logging.getLogger("llm")


def resolve_provider(settings: Settings) -> str:
    if settings.llm_provider == "auto":
        return "anthropic" if settings.anthropic_api_key else "mock"
    return settings.llm_provider


def get_chat_model(settings: Settings | None = None) -> BaseChatModel | None:
    """Return a LangChain chat model, or None when running offline (mock)."""
    settings = settings or get_settings()
    provider = resolve_provider(settings)
    if provider == "mock":
        log.warning("No LLM configured (LLM_PROVIDER=%s): using offline rule-based intent detection.", settings.llm_provider)
        return None
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        # No temperature/top_p: newer Claude models reject non-default sampling params.
        # Intent extraction is simple, so ask for low reasoning effort (fast + cheap).
        return ChatAnthropic(
            model=settings.llm_model,
            api_key=settings.anthropic_api_key,
            timeout=settings.llm_timeout,
            max_tokens=1024,
            max_retries=2,
            effort="low",
        )
    if provider == "openai":  # optional: pip install langchain-openai
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=settings.llm_model, timeout=settings.llm_timeout)
    raise ValueError(f"Unknown LLM_PROVIDER '{provider}' (use anthropic, openai, mock or auto)")
