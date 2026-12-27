"""Dependency health probes for /ready and the admin system panel."""

import asyncio
import logging
import time

import asyncpg
import httpx
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.redis_client import get_redis

logger = logging.getLogger(__name__)

_GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
_LLM_CACHE_SECONDS = 60.0
_llm_cache: dict = {"status": None, "expires": 0.0}


async def check_db() -> str:
    try:
        async with AsyncSessionLocal() as session:
            await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=3.0)
        return "ok"
    except (SQLAlchemyError, asyncpg.PostgresError, asyncpg.InterfaceError, OSError, TimeoutError):
        # asyncpg errors raised while connecting (e.g. TooManyConnectionsError) are not wrapped by SQLAlchemy.
        logger.warning("Database health check failed", exc_info=True)
        return "error"


async def check_redis() -> str:
    try:
        await asyncio.wait_for(get_redis().ping(), timeout=2.0)
        return "ok"
    except (RedisError, OSError, TimeoutError):
        logger.warning("Redis health check failed")
        return "error"


def _ping_workers() -> str:
    from app.tasks.celery_app import celery_app

    replies = celery_app.control.ping(timeout=1.0)
    return "ok" if replies else "error"


async def check_worker() -> str:
    if settings.TASKS_INLINE:
        return "unknown"
    try:
        return await asyncio.wait_for(asyncio.to_thread(_ping_workers), timeout=3.0)
    except Exception:
        logger.warning("Celery worker ping failed", exc_info=True)
        return "unknown"


async def check_llm() -> str:
    if not settings.GROQ_API_KEY:
        return "unconfigured"
    if _llm_cache["status"] and time.monotonic() < _llm_cache["expires"]:
        return _llm_cache["status"]
    status = await _probe_groq()
    _llm_cache.update(status=status, expires=time.monotonic() + _LLM_CACHE_SECONDS)
    return status


async def _probe_groq() -> str:
    headers = {"Authorization": f"Bearer {settings.GROQ_API_KEY}"}
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(_GROQ_MODELS_URL, headers=headers)
        return "ok" if response.status_code == 200 else "error"
    except httpx.HTTPError:
        return "error"
