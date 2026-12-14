"""Structured logging (structlog) with request-scoped context and secret redaction."""

import logging
import re
import sys
from collections.abc import Iterable, MutableMapping
from typing import Any

import structlog

_SENSITIVE_KEYS = {"password", "token", "access_token", "refresh_token", "authorization", "secret"}


def _redact(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    for key in list(event_dict):
        if key.lower() in _SENSITIVE_KEYS:
            event_dict[key] = "[REDACTED]"
    return event_dict


# Credentials passed as URL parameters (e.g. "...&apiKey=abc") or bearer headers.
_SECRET_PATTERN = re.compile(
    r"(?i)((?:api[_-]?key|apikey|key|token|access_token|secret|password)=)[^&\s\"'<>]+"
    r"|(bearer\s+)[\w.~+/-]+=*"
)
_secret_values: tuple[str, ...] = ()


def scrub(text: str) -> str:
    """Remove configured secret values and credential-looking parameters from text."""
    for secret in _secret_values:
        text = text.replace(secret, "[REDACTED]")
    return _SECRET_PATTERN.sub(lambda m: (m.group(1) or m.group(2)) + "[REDACTED]", text)


def _scrub_strings(
    _: Any, __: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    # Runs after exceptions are formatted, so tracebacks are scrubbed too.
    for key, value in event_dict.items():
        if isinstance(value, str):
            event_dict[key] = scrub(value)
    return event_dict


class _ScrubFilter(logging.Filter):
    """Same scrubbing for standard-library loggers (uvicorn, sqlalchemy, httpx...)."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = scrub(record.getMessage())
        record.args = None
        if record.exc_info:
            record.exc_text = scrub(logging.Formatter().formatException(record.exc_info))
            record.exc_info = None
        return True


def configure_logging(
    level: str = "INFO", json: bool = False, secrets: Iterable[str | None] = ()
) -> None:
    global _secret_values
    # Longest first, so a secret containing another is fully replaced. Very short values
    # would redact ordinary text and are not real keys.
    _secret_values = tuple(sorted({s for s in secrets if s and len(s) >= 8}, key=len, reverse=True))
    shared: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _redact,
    ]
    renderer: Any = structlog.processors.JSONRenderer() if json else structlog.dev.ConsoleRenderer()
    structlog.configure(
        processors=[*shared, structlog.processors.format_exc_info, _scrub_strings, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        logger_factory=structlog.PrintLoggerFactory(sys.stdout),
        cache_logger_on_first_use=True,
    )
    # Route stdlib logs (uvicorn, sqlalchemy) through the same level.
    logging.basicConfig(level=level, stream=sys.stdout, format="%(levelname)s %(name)s %(message)s")
    for handler in logging.getLogger().handlers:
        if not any(isinstance(f, _ScrubFilter) for f in handler.filters):
            handler.addFilter(_ScrubFilter())
    # httpx logs full request URLs at INFO, and some providers take API keys as query
    # parameters. Keep those out of the logs.
    for noisy in ("httpx", "httpx2", "httpcore", "google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str | None = None) -> Any:
    return structlog.get_logger(name)
