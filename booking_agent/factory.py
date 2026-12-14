"""Wires the components together (composition root)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx

from .config import Settings
from .core.agent import BookingAgent
from .core.conversation import SessionStore
from .core.runtime import Clock
from .core.tools import ToolRegistry
from .domains.clinic.client import ClinicApiClient
from .domains.clinic.tools import clinic_tools
from .domains.flourish.client import FlourishApiClient
from .domains.flourish.tools import flourish_tools
from .domains.shared_tools import shared_tools
from .llm.base import LLMProvider


def build_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register_all(shared_tools())
    registry.register_all(clinic_tools())
    registry.register_all(flourish_tools())
    return registry


def build_llm(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "anthropic":
        from .llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(
            model=settings.anthropic_model,
            effort=settings.anthropic_effort,
            fallbacks=settings.anthropic_fallbacks,
        )
    from .llm.openai_provider import OpenAIProvider

    if settings.llm_provider == "openai":
        return OpenAIProvider(model=settings.openai_model, api_key=os.environ.get("OPENAI_API_KEY"))
    if settings.llm_provider in ("grok", "xai"):
        return OpenAIProvider(
            model=settings.grok_model,
            base_url="https://api.x.ai/v1",
            api_key=os.environ.get("XAI_API_KEY"),
            api_key_env="XAI_API_KEY",
            label="xAI Grok",
        )
    if settings.llm_provider == "groq":
        return OpenAIProvider(
            model=settings.groq_model,
            base_url="https://api.groq.com/openai/v1",
            api_key=os.environ.get("GROQ_API_KEY"),
            api_key_env="GROQ_API_KEY",
            label="Groq",
        )
    raise ValueError(
        f"Unknown LLM_PROVIDER {settings.llm_provider!r} (use 'anthropic', 'openai', 'grok' or 'groq')"
    )


def _http_client(base_url: Optional[str], mock_app_factory, clock: Clock, timeout: float) -> httpx.AsyncClient:
    if base_url:  # real (or separately running) backend over HTTP
        return httpx.AsyncClient(base_url=base_url, timeout=timeout)
    # In-process MOCK backend: same HTTP contract, no network hop.
    app = mock_app_factory(clock.now)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://mock", timeout=timeout)


@dataclass
class AppContainer:
    settings: Settings
    agent: BookingAgent
    sessions: SessionStore
    clients: Dict[str, Any]
    clock: Clock
    mock_apps: Dict[str, Any]

    async def aclose(self) -> None:
        for c in self.clients.values():
            await c.aclose()


def build_container(
    settings: Optional[Settings] = None,
    llm: Optional[LLMProvider] = None,
    clock: Optional[Clock] = None,
) -> AppContainer:
    from mock_backends import create_clinic_app, create_flourish_app

    settings = settings or Settings.from_env()
    clock = clock or Clock(settings.timezone)
    mock_apps: Dict[str, Any] = {}

    def track(name, factory):
        def make(now_fn):
            app = factory(now_fn)
            mock_apps[name] = app
            return app

        return make

    clients = {
        "clinic": ClinicApiClient(
            _http_client(settings.clinic_api_url, track("clinic", create_clinic_app), clock, settings.api_timeout_seconds)
        ),
        "flourish": FlourishApiClient(
            _http_client(settings.flourish_api_url, track("flourish", create_flourish_app), clock, settings.api_timeout_seconds)
        ),
    }
    agent = BookingAgent(llm=llm or build_llm(settings), registry=build_registry(), clients=clients, clock=clock)
    return AppContainer(settings, agent, SessionStore(), clients, clock, mock_apps)
