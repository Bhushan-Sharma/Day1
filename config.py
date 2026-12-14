"""Central configuration: environments, settings, clock and logging.

The runtime environment (which business app the agent is embedded in) is an
explicit input to the agent -- it is never guessed by the LLM alone.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import date
from enum import Enum
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
PLAYBOOK_DIR = BASE_DIR / "playbooks"

load_dotenv(BASE_DIR / ".env")


class Environment(str, Enum):
    """Business applications the agent can run inside."""

    CLINIC = "clinic"
    FLORIST = "florist"
    UNKNOWN = "unknown"  # host app did not say; agent may ask / infer

    @classmethod
    def parse(cls, value: "str | Environment | None") -> "Environment":
        if isinstance(value, cls):
            return value
        if not value:
            return cls.UNKNOWN
        try:
            return cls(str(value).strip().lower())
        except ValueError:
            return cls.UNKNOWN


def _resolve_path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else BASE_DIR / p


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    llm_model: str
    llm_timeout: float
    anthropic_api_key: str | None
    max_retries: int
    retry_backoff: float
    db_path: Path
    log_level: str
    log_file: Path | None

    @classmethod
    def from_env(cls) -> "Settings":
        log_file = os.getenv("LOG_FILE", "logs/agent.log")
        return cls(
            llm_provider=os.getenv("LLM_PROVIDER", "auto").lower(),
            llm_model=os.getenv("LLM_MODEL", "claude-opus-5-5"),
            llm_timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "30")),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
            max_retries=int(os.getenv("MAX_RETRIES", "2")),
            retry_backoff=float(os.getenv("RETRY_BACKOFF_SECONDS", "0.5")),
            db_path=_resolve_path(os.getenv("BOOKING_DB_PATH", "data/booking.db")),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            log_file=_resolve_path(log_file) if log_file else None,
        )


def get_settings() -> Settings:
    """Read settings fresh each call so tests can override env vars."""
    return Settings.from_env()


def today() -> date:
    """Current date; overridable via BOOKING_AGENT_TODAY for reproducible runs."""
    override = os.getenv("BOOKING_AGENT_TODAY")
    return date.fromisoformat(override) if override else date.today()


def setup_logging(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if settings.log_file:
        settings.log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(settings.log_file))
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )
