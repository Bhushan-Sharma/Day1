"""Recognising "the database is unreachable" and remembering it briefly.

The chat is open to anyone, so a database outage must not take the assistant down:
DB-backed endpoints answer 503 `database_unavailable` (the frontend then switches to the
stateless chat), and best-effort writes such as the tool audit log are skipped while the
database is known to be down instead of waiting on a connect timeout every time.
"""

import time

import asyncpg  # type: ignore[import-untyped]
from redis import exceptions as redis_exc
from sqlalchemy import exc as sa_exc

_DOWN_FOR_SECONDS = 10.0
_down_until = 0.0

_UNAVAILABLE = (
    ConnectionError,  # includes ConnectionRefusedError / ConnectionResetError
    TimeoutError,
    asyncpg.CannotConnectNowError,
    asyncpg.ConnectionDoesNotExistError,
    asyncpg.exceptions.InterfaceError,
    sa_exc.InterfaceError,
    # Redis backs sessions' rate limits and chat locks: unreachable Redis means the saved
    # chat cannot run either, so the frontend should switch to the stateless chat.
    redis_exc.ConnectionError,
    redis_exc.TimeoutError,
)


def is_unavailable_error(exc: BaseException) -> bool:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, sa_exc.DBAPIError) and current.connection_invalidated:
            return True
        if isinstance(current, sa_exc.OperationalError | sa_exc.TimeoutError):
            return True  # includes connection-pool timeouts
        if isinstance(current, _UNAVAILABLE) or _is_socket_error(current):
            return True
        orig = getattr(current, "orig", None)
        current = (
            orig if isinstance(orig, BaseException) else (current.__cause__ or current.__context__)
        )
    return False


def _is_socket_error(exc: BaseException) -> bool:
    # gaierror (unknown host), "network unreachable" and friends; not redis/httpx errors,
    # which wrap theirs in their own exception types.
    return type(exc) is OSError or type(exc).__module__ == "socket"


def mark_down() -> None:
    global _down_until
    _down_until = time.monotonic() + _DOWN_FOR_SECONDS


def mark_up() -> None:
    global _down_until
    _down_until = 0.0


def recently_down() -> bool:
    return time.monotonic() < _down_until
