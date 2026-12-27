"""Redis-backed rate limiting as a FastAPI dependency.

Algorithm: sliding-window counter (two fixed one-minute buckets, the previous one weighted by
how much of it still overlaps the window). One INCR + one GET per request, accurate to ~1%.
Identity: verified API key (hashed, API-key routes only) > authenticated user id > client IP.
Fails open if Redis is down.
"""

import hashlib
import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, Request, Response, status
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.deps import get_db
from app.core.config import settings
from app.core.metrics import RAG_QUERIES_TOTAL, RATE_LIMITED_TOTAL
from app.core.middleware import RATE_LIMIT_HEADERS_SCOPE_KEY
from app.core.redis_client import get_redis
from app.core.security import API_KEY_PREFIX, decode_token, hash_api_key
from app.models.api_key import APIKey
from app.services.platform_settings import get_platform_settings
from app.services.usage import record_query

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60
DAY_SECONDS = 86400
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


def _api_key_header(request: Request) -> str | None:
    api_key = request.headers.get("x-api-key")
    token = _bearer_token(request)
    if not api_key and token and token.startswith(API_KEY_PREFIX):
        api_key = token
    return api_key.strip() if api_key else None


async def verified_api_key(request: Request, db: AsyncSession) -> str | None:
    """The request's API key, only if it is a real active key (else None).
    Unvalidated keys must never pick the bucket: a random header would get a fresh one per request."""
    api_key = _api_key_header(request)
    if not api_key or not api_key.startswith(API_KEY_PREFIX) or len(api_key) > 128:
        return None
    statement = select(APIKey.id).where(APIKey.key_hash == hash_api_key(api_key), APIKey.is_active == True)  # noqa: E712
    return api_key if (await db.execute(statement)).first() else None


def rate_limit_identity(request: Request, verified_key: str | None = None) -> str:
    """Bucket identity: a verified API key > an authenticated user id > the client IP."""
    if verified_key:
        return "key:" + hashlib.sha256(verified_key.encode("utf-8")).hexdigest()[:24]
    token = _bearer_token(request)
    payload = decode_token(token) if token and not token.startswith(API_KEY_PREFIX) else None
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


def _set_headers(request: Request, response: Response, limit: int, remaining: int) -> dict[str, str]:
    """Set the headers on the success response and stash them on the ASGI scope, where
    RequestContextMiddleware adds them to error responses (401/4xx raised after this dependency)."""
    headers = {"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": str(remaining)}
    response.headers.update(headers)
    request.scope[RATE_LIMIT_HEADERS_SCOPE_KEY] = headers
    return headers


def rate_limit(scope: str, limit: int | None = None, by_api_key: bool = False) -> Callable[..., Awaitable[None]]:
    """Dependency factory. `limit` (requests/minute) defaults to the admin-controlled
    platform setting `rate_limit_per_minute`. Set `by_api_key` only on routes that authenticate
    with an API key: the key then picks the bucket, but only after it is verified."""

    async def dependency(request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return
        effective_limit = limit or (await get_platform_settings(db)).rate_limit_per_minute
        try:
            verified_key = await verified_api_key(request, db) if by_api_key else None
            allowed, remaining, retry_after = await hit(scope, rate_limit_identity(request, verified_key), effective_limit)
        except (RedisError, OSError):
            logger.warning("Rate limiter unavailable (Redis error); allowing request", extra={"scope": scope})
            return

        headers = _set_headers(request, response, effective_limit, remaining)
        if allowed:
            return

        RATE_LIMITED_TOTAL.labels(scope=scope).inc()
        if scope == "chat":
            await _record_rejected_chat(request, db)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please slow down and retry shortly.",
            headers={**headers, "Retry-After": str(retry_after)},
        )

    return dependency


def _seconds_until_utc_midnight(now: float) -> int:
    return max(int(DAY_SECONDS - (now % DAY_SECONDS)), 1)


async def consume_daily(scope: str, identity: str, amount: int, limit: int, now: float | None = None) -> bool:
    """Spend `amount` from a per-identity budget that resets at 00:00 UTC. Returns False (and
    spends nothing) when it would go over `limit`. Raises RedisError."""
    now = time.time() if now is None else now
    key = f"{_KEY_PREFIX}:day:{scope}:{identity}:{int(now // DAY_SECONDS)}"
    redis = get_redis()
    async with redis.pipeline(transaction=False) as pipe:
        pipe.incrby(key, amount)
        pipe.expire(key, DAY_SECONDS * 2)
        total, _ = await pipe.execute()
    if int(total) <= limit:
        return True
    await redis.decrby(key, amount)
    return False


def daily_quota_exceeded(scope: str, detail: str) -> HTTPException:
    RATE_LIMITED_TOTAL.labels(scope=f"{scope}_daily").inc()
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=detail,
        headers={"Retry-After": str(_seconds_until_utc_midnight(time.time()))},
    )


def daily_chat_quota(by_api_key: bool = False) -> Callable[..., Awaitable[None]]:
    """Per-identity daily cap on LLM-backed chat requests (CHAT_DAILY_LIMIT_PER_IDENTITY, 0 = off).
    Bounds how much of the shared Groq daily quota one client can spend."""

    async def dependency(request: Request, db: AsyncSession = Depends(get_db)) -> None:
        limit = settings.CHAT_DAILY_LIMIT_PER_IDENTITY
        if not settings.RATE_LIMIT_ENABLED or limit <= 0:
            return
        try:
            verified_key = await verified_api_key(request, db) if by_api_key else None
            identity = rate_limit_identity(request, verified_key)
            allowed = await consume_daily("chat", identity, 1, limit)
        except (RedisError, OSError):
            logger.warning("Daily chat quota unavailable (Redis error); allowing request")
            return
        if allowed:
            return
        await _record_rejected_chat(request, db)
        raise daily_quota_exceeded("chat", f"Daily chat limit reached ({limit} messages). It resets at 00:00 UTC.")

    return dependency
