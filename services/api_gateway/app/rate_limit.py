"""
Simple fixed-window rate limiter backed by Redis, keyed by client IP
(or authenticated user id when available). Not a replacement for a real
API-management product, but demonstrates the pattern the gateway is
responsible for.
"""
import time

import redis.asyncio as redis

from app.config import REDIS_URL, RATE_LIMIT_PER_MINUTE

_redis = redis.from_url(REDIS_URL, decode_responses=True)


async def check_rate_limit(key: str) -> bool:
    window = int(time.time() // 60)
    redis_key = f"ratelimit:{key}:{window}"
    count = await _redis.incr(redis_key)
    if count == 1:
        await _redis.expire(redis_key, 60)
    return count <= RATE_LIMIT_PER_MINUTE
