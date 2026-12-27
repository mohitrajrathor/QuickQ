"""Revoked refresh tokens (logout), keyed by the token's jti until it would have expired.

Fails open when Redis is unavailable: logout then only clears the client-side session.
"""
import logging
import time

from redis.exceptions import RedisError

from app.core.redis_client import get_redis

logger = logging.getLogger(__name__)

_KEY_PREFIX = "quickq:revoked"


async def revoke(jti: str, expires_at: float) -> None:
    ttl = int(expires_at - time.time())
    if ttl <= 0:
        return
    try:
        await get_redis().set(f"{_KEY_PREFIX}:{jti}", "1", ex=ttl)
    except (RedisError, OSError):
        logger.warning("Could not revoke refresh token (Redis unavailable)")


async def is_revoked(jti: str) -> bool:
    try:
        return bool(await get_redis().exists(f"{_KEY_PREFIX}:{jti}"))
    except (RedisError, OSError):
        logger.warning("Refresh token denylist unavailable (Redis error); treating token as valid")
        return False
