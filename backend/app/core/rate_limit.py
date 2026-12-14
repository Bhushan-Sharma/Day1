"""Fixed-window rate limiting in Redis.

The app is open to anyone and each message costs LLM tokens, so limits are enforced per
guest (messages) and per client IP (new guest sessions).
"""

from redis.asyncio import Redis

from app.core.errors import RateLimitedError


async def hit(redis: Redis, key: str, limit: int, window_seconds: int, message: str) -> None:
    """Count one request against `key`; raise RateLimitedError once `limit` is exceeded."""
    full_key = f"rl:{key}:{window_seconds}"
    async with redis.pipeline(transaction=True) as pipe:
        pipe.incr(full_key)
        pipe.expire(full_key, window_seconds, nx=True)
        pipe.ttl(full_key)
        count, _, ttl = await pipe.execute()
    if int(count) > limit:
        raise RateLimitedError(message, retry_after=max(int(ttl), 1))
