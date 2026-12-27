"""Redis-backed rate limiting as a FastAPI dependency.

Algorithm: sliding-window counter (two fixed one-minute buckets, the previous one weighted by
how much of it still overlaps the window). One INCR + one GET per request, accurate to ~1%.
Identity: API key (hashed) > authenticated user id > client IP. Fails open if Redis is down.
"""

import hashlib
import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, Request, Response, status
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.config import settings
from app.core.metrics import RAG_QUERIES_TOTAL, RATE_LIMITED_TOTAL
from app.core.redis_client import get_redis
from app.core.security import API_KEY_PREFIX, decode_token
from app.services.platform_settings import get_platform_settings
from app.services.usage import record_query

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60
_KEY_PREFIX = "quickq:rl"


def client_ip(request: Request) -> str:
    """Client IP, honouring X-Forwarded-For entries appended by TRUSTED_PROXY_HOPS proxies."""
    forwarded = request.headers.get("x-forwarded-for")
    hops = settings.TRUSTED_PROXY_HOPS
    if forwarded and hops > 0:
        parts = [part.strip() for part in forwarded.split(",") if part.strip()]
        if parts:
            return parts[max(len(parts) - hops, 0)]
    return request.client.host if request.client else "unknown"


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return None


def rate_limit_identity(request: Request) -> str:
    api_key = request.headers.get("x-api-key")
    token = _bearer_token(request)
    if not api_key and token and token.startswith(API_KEY_PREFIX):
        api_key = token
    if api_key:
        return "key:" + hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:24]
    payload = decode_token(token) if token else None
    if payload and payload.get("type") == "access" and payload.get("sub"):
        return f"user:{payload['sub']}"
    return f"ip:{client_ip(request)}"


async def hit(scope: str, identity: str, limit: int, now: float | None = None) -> tuple[bool, int, int]:
    """Count one request. Returns (allowed, remaining, retry_after_seconds). Raises RedisError."""
    now = time.time() if now is None else now
    window = int(now // WINDOW_SECONDS)
    elapsed_fraction = (now % WINDOW_SECONDS) / WINDOW_SECONDS
    current_key = f"{_KEY_PREFIX}:{scope}:{identity}:{window}"
    previous_key = f"{_KEY_PREFIX}:{scope}:{identity}:{window - 1}"

    redis = get_redis()
    async with redis.pipeline(transaction=False) as pipe:
        pipe.incr(current_key)
        pipe.expire(current_key, WINDOW_SECONDS * 2)
        pipe.get(previous_key)
        current_count, _, previous_raw = await pipe.execute()

    weighted = int(previous_raw or 0) * (1 - elapsed_fraction) + int(current_count)
    remaining = max(int(limit - weighted), 0)
    if weighted <= limit:
        return True, remaining, 0
    retry_after = max(int(WINDOW_SECONDS - (now % WINDOW_SECONDS)), 1)
    return False, 0, retry_after


async def _record_rejected_chat(request: Request, db: AsyncSession) -> None:
    raw_id = request.path_params.get("chatbot_id")
    try:
        chatbot_id = uuid.UUID(str(raw_id)) if raw_id else None
    except ValueError:
        chatbot_id = None
    if chatbot_id is None:
        return
    channel = "web" if "/chat/web/" in request.url.path else "api"
    RAG_QUERIES_TOTAL.labels(mode="unknown", status="rate_limited").inc()
    await record_query(
        db, chatbot_id=chatbot_id, user_id=None, channel=channel, mode="unknown",
        status="rate_limited", latency_ms=0.0, model=None, fallback_used=False,
        prompt_tokens=0, completion_tokens=0, retrieved_chunks=0, guardrail_reason=None, error=None,
    )


def rate_limit(scope: str, limit: int | None = None) -> Callable[..., Awaitable[None]]:
    """Dependency factory. `limit` (requests/minute) defaults to the admin-controlled
    platform setting `rate_limit_per_minute`."""

    async def dependency(request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return
        effective_limit = limit or (await get_platform_settings(db)).rate_limit_per_minute
        try:
            allowed, remaining, retry_after = await hit(scope, rate_limit_identity(request), effective_limit)
        except (RedisError, OSError):
            logger.warning("Rate limiter unavailable (Redis error); allowing request", extra={"scope": scope})
            return

        response.headers["X-RateLimit-Limit"] = str(effective_limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        if allowed:
            return

        RATE_LIMITED_TOTAL.labels(scope=scope).inc()
        if scope == "chat":
            await _record_rejected_chat(request, db)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please slow down and retry shortly.",
            headers={
                "Retry-After": str(retry_after),
                "X-RateLimit-Limit": str(effective_limit),
                "X-RateLimit-Remaining": "0",
            },
        )

    return dependency
