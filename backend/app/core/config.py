"""Application settings, loaded from environment variables (and `.env` in development)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["gemini", "anthropic", "openai"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Universal Agent Platform"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    log_json: bool = False

    database_url: str = "postgresql+asyncpg://uap:uap@localhost:5433/uap"
    redis_url: str = "redis://localhost:6380/0"

    # --- Guest sessions (no login: anyone can use the app) ---
    session_cookie_name: str = "uap_session"
    session_ttl_days: int = Field(default=180, ge=1)

    cors_origins: list[str] = ["http://localhost:5173"]

    # --- LLM providers. A provider is enabled only when its API key is set. ---
    gemini_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    llm_primary_provider: ProviderName = "anthropic"
    # Browser end-to-end tests only: a deterministic offline LLM (app/llm/scripted.py).
    llm_scripted: bool = False
    # Empty string in .env means "no fallback".
    llm_fallback_provider: ProviderName | None = None
    # Model per role: "chat" writes user-facing replies; "fast" does small internal jobs
    # (titles now; triage and slot extraction in later phases).
    gemini_chat_model: str = "gemini-3.8-flash"
    gemini_fast_model: str = "gemini-3.5-flash-lite"
    anthropic_chat_model: str = "claude-sonnet-5-5"
    anthropic_fast_model: str = "claude-haiku-5-5"
    openai_chat_model: str = "gpt-5"
    openai_fast_model: str = "gpt-5-mini"
    llm_timeout_seconds: float = Field(default=60, gt=0)
    # One SDK retry per model; overloaded models then fall through to the next model.
    llm_max_retries: int = Field(default=1, ge=0)
    llm_max_output_tokens: int = Field(default=2048, ge=64)
    # Rough budget for conversation history sent to the model (characters, ~4 chars/token).
    llm_history_char_budget: int = Field(default=48_000, ge=2_000)

    # --- Tools ---
    # Mock tools return fake data for development; never allowed in production.
    enable_mock_tools: bool = False
    agent_max_tool_rounds: int = Field(default=4, ge=1, le=8)
    agent_max_tool_calls_per_round: int = Field(default=4, ge=1, le=10)
    http_user_agent: str = "UniversalAgentPlatform/0.1"
    # News (gnews.io). The news tool is enabled only when this key is set.
    gnews_api_key: SecretStr | None = None
    # Restaurant search. With GEOAPIFY_API_KEY set, Geoapify Places is used; otherwise
    # OpenStreetMap via Overpass (no key, best effort: the public server is often busy;
    # point OVERPASS_URL at your own instance for production).
    geoapify_api_key: SecretStr | None = None
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    # Web search. With TAVILY_API_KEY (tavily.com, free tier) the agent searches the live
    # web; without it, web_search falls back to Wikipedia (encyclopedic, not live news).
    tavily_api_key: SecretStr | None = None

    # --- Tracing (OpenTelemetry). Off unless an OTLP/HTTP endpoint is set, e.g.
    # http://localhost:4318 for a local Jaeger (docker compose --profile tracing up -d).
    otel_exporter_otlp_endpoint: str | None = None
    otel_service_name: str = "uap-backend"
    otel_sample_ratio: float = Field(default=1.0, ge=0, le=1)

    # --- Abuse and cost guards (the app is open to anyone) ---
    max_message_chars: int = Field(default=4_000, ge=1)
    rate_limit_messages_per_minute: int = Field(default=10, ge=1)
    rate_limit_messages_per_day: int = Field(default=200, ge=1)
    rate_limit_sessions_per_ip_per_hour: int = Field(default=20, ge=1)

    @model_validator(mode="after")
    def _no_mocks_in_production(self) -> "Settings":
        if self.is_production and self.enable_mock_tools:
            raise ValueError("ENABLE_MOCK_TOOLS must be false in production")
        if self.is_production and self.llm_scripted:
            raise ValueError("LLM_SCRIPTED must be false in production")
        return self

    @field_validator("llm_fallback_provider", mode="before")
    @classmethod
    def _empty_is_none(cls, value: object) -> object:
        return None if value == "" else value

    def secret_values(self) -> list[str]:
        """Values of every secret setting, so logs can redact them wherever they appear."""
        return [
            v.get_secret_value()
            for v in (getattr(self, name) for name in type(self).model_fields)
            if isinstance(v, SecretStr)
        ]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
