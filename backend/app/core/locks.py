"""Per-conversation Redis lock: one reply or action at a time in a conversation."""

import secrets
import uuid

from redis.asyncio import Redis

from app.core.logging import get_logger

log = get_logger(__name__)

LOCK_TTL_SECONDS = 180
_RELEASE = """
if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) end
return 0
"""


def conversation_lock_key(conversation_id: uuid.UUID) -> str:
    return f"lock:conversation:{conversation_id}"


async def acquire(redis: Redis, key: str) -> str | None:
    """Returns a token if the lock was taken, else None."""
    token = secrets.token_hex(8)
    return token if await redis.set(key, token, nx=True, ex=LOCK_TTL_SECONDS) else None


async def release(redis: Redis, key: str, token: str) -> None:
    try:
        await redis.eval(_RELEASE, 1, key, token)
    except Exception as exc:  # the TTL frees it anyway
        log.warning("lock_release_failed", error=type(exc).__name__)
