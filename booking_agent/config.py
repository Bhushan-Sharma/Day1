"""Configuration (environment variables, optionally from a .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass


@dataclass
class Settings:
    llm_provider: str = "anthropic"  # anthropic | openai | grok | groq
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "medium"
    anthropic_fallbacks: str = "default"  # "off" to disable server-side refusal fallbacks
    openai_model: str = "gpt-4.1"
    grok_model: str = "grok-4"  # xAI
    groq_model: str = "openai/gpt-oss-120b"  # Groq
    environment_type: str = "auto"  # clinic | flourish | auto (default for new sessions)
    timezone: str = "UTC"
    clinic_api_url: Optional[str] = None  # unset -> in-process MOCK clinic backend
    flourish_api_url: Optional[str] = None  # unset -> in-process MOCK Flourish backend
    api_timeout_seconds: float = 10.0

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            llm_provider=e("LLM_PROVIDER", "anthropic").lower(),
            anthropic_model=e("ANTHROPIC_MODEL", "claude-opus-5-5"),
            anthropic_effort=e("ANTHROPIC_EFFORT", "medium"),
            anthropic_fallbacks=e("ANTHROPIC_FALLBACKS", "default"),
            openai_model=e("OPENAI_MODEL", "gpt-4.1"),
            grok_model=e("GROK_MODEL", "grok-4"),
            groq_model=e("GROQ_MODEL", "openai/gpt-oss-120b"),
            environment_type=e("ENVIRONMENT_TYPE", "auto").lower(),
            timezone=e("BUSINESS_TIMEZONE", "UTC"),
            clinic_api_url=e("CLINIC_API_URL") or None,
            flourish_api_url=e("FLOURISH_API_URL") or None,
            api_timeout_seconds=float(e("API_TIMEOUT_SECONDS", "10")),
        )
