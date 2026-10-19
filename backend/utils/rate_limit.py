"""Small fixed-window rate limiter backed by Redis.

It fails open: when Redis is unreachable the request is allowed and a warning is logged, so a
cache outage never turns into an authentication outage.
"""
import logging
from dataclasses import dataclass

from redis.exceptions import RedisError

from ..services.redis_camera_service import redis_client

logger = logging.getLogger(__name__)

_PREFIX = "ratelimit:"


@dataclass(frozen=True)
class RateLimitStatus:
    allowed: bool
    retry_after: int = 0


def hit(key: str, limit: int, window_seconds: int) -> RateLimitStatus:
    """Count one attempt for `key` (atomic INCR) and tell whether it is still within `limit` per window."""
    redis_key = _PREFIX + key
    try:
        pipe = redis_client.pipeline()
        pipe.incr(redis_key)
        # Only sets the expiry when the key has none (Redis >= 7), so a crash between INCR and
        # EXPIRE can never leave a counter that lives forever.
        pipe.expire(redis_key, window_seconds, nx=True)
        pipe.ttl(redis_key)
        count, _, ttl = pipe.execute()
    except RedisError as exc:
        logger.warning("Rate limiter unavailable (%s); allowing request", exc)
        return RateLimitStatus(True)

    if count > limit:
        return RateLimitStatus(False, max(1, int(ttl if ttl and ttl > 0 else window_seconds)))
    return RateLimitStatus(True)


def reset(key: str) -> None:
    try:
        redis_client.delete(_PREFIX + key)
    except RedisError:
        pass
