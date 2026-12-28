"""Per-query usage logging (query_logs). Feeds the admin KPI dashboard."""

import logging
import uuid
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.query_log import QueryLog

logger = logging.getLogger(__name__)

QueryStatus = Literal["ok", "blocked_input", "blocked_output", "error", "rate_limited"]
_MAX_TEXT = 500


def _clip(value: str | None) -> str | None:
    if value is None:
        return None
    return value[:_MAX_TEXT]


async def record_query(
    db: AsyncSession,
    *,
    chatbot_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    channel: Literal["web", "api"],
    mode: str,
    status: QueryStatus,
    latency_ms: float,
    model: str | None,
    fallback_used: bool,
    provider: str | None = None,
    prompt_tokens: int,
    completion_tokens: int,
    retrieved_chunks: int,
    guardrail_reason: str | None,
    error: str | None,
) -> None:
    """Persist one query_logs row. Never raises: usage logging must not break chat."""
    try:
        db.add(
            QueryLog(
                chatbot_id=chatbot_id,
                user_id=user_id,
                channel=channel,
                mode=mode,
                status=status,
                latency_ms=float(latency_ms or 0.0),
                model=model,
                provider=provider,
                fallback_used=bool(fallback_used),
                prompt_tokens=int(prompt_tokens or 0),
                completion_tokens=int(completion_tokens or 0),
                retrieved_chunks=int(retrieved_chunks or 0),
                guardrail_reason=_clip(guardrail_reason),
                error=_clip(error),
            )
        )
        await db.commit()
    except Exception:
        logger.warning("Failed to record query log", exc_info=True)
        await _safe_rollback(db)


async def _safe_rollback(db: AsyncSession) -> None:
    try:
        await db.rollback()
    except Exception:
        logger.debug("Rollback after failed query log also failed", exc_info=True)
