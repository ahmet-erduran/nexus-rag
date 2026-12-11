"""Sliding-window rate limiting, shared through Redis when it is available."""

import time
import uuid
from collections import defaultdict, deque
from typing import Protocol

from redis.asyncio import Redis
from redis.exceptions import RedisError

from nexus_rag.logging import get_logger

log = get_logger(__name__)
WINDOW_SECONDS = 60


class RateLimiter(Protocol):
    async def hit(self, key: str, limit: int) -> int:
        """Record a request. Returns 0 when allowed, else seconds until retry."""
        ...


class MemoryRateLimiter:
    """Per-process limiter for tests, single-process runs, and Redis outages."""

    def __init__(self, max_keys: int = 50_000) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._max_keys = max_keys

    async def hit(self, key: str, limit: int) -> int:
        now = time.monotonic()
        if len(self._hits) > self._max_keys:
            self._evict(now)
        window = self._hits[key]
        while window and window[0] <= now - WINDOW_SECONDS:
            window.popleft()
        if len(window) >= limit:
            return max(1, int(window[0] + WINDOW_SECONDS - now) + 1)
        window.append(now)
        return 0

    def _evict(self, now: float) -> None:
        stale = [k for k, w in self._hits.items() if not w or w[-1] <= now - WINDOW_SECONDS]
        for key in stale:
            del self._hits[key]


class RedisRateLimiter:
    """Atomic sliding window over a sorted set.

    If Redis is unreachable the limiter degrades to a per-process window instead of
    either blocking all traffic or disabling brute-force protection.
    """

    _SCRIPT = """
    redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1] - ARGV[2])
    if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[3]) then
        local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
        return math.max(1, math.ceil(oldest[2] + ARGV[2] - ARGV[1]))
    end
    redis.call('ZADD', KEYS[1], ARGV[1], ARGV[4])
    redis.call('EXPIRE', KEYS[1], ARGV[2])
    return 0
    """

    def __init__(self, redis: "Redis") -> None:
        self._redis = redis
        self._script = redis.register_script(self._SCRIPT)
        self._fallback = MemoryRateLimiter()

    async def hit(self, key: str, limit: int) -> int:
        try:
            result = await self._script(
                keys=[f"nexus:rl:{key}"],
                args=[time.time(), WINDOW_SECONDS, limit, uuid.uuid4().hex],
            )
            return int(result)
        except (RedisError, OSError) as exc:
            log.warning("rate_limiter_degraded", error=str(exc))
            return await self._fallback.hit(key, limit)
