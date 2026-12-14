"""Shared Redis client. In Phase 1 it is only used by the readiness probe;
later phases use it for caching, rate limiting and per-conversation locks."""

from functools import lru_cache

from redis.asyncio import Redis

from app.core.config import get_settings


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(
        get_settings().redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=3,
    )
