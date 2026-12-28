"""Admin-editable runtime settings stored in the single-row `platform_settings` table.

Reads are cached in-process for CACHE_TTL_SECONDS so hot paths (chat, rate limiting)
do not hit the database on every request. Defaults come from environment config.
"""

import logging
import time
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.platform_setting import PlatformSettingRow
from app.models.user import User
from app.services.audit import add_audit_log

logger = logging.getLogger(__name__)

CACHE_TTL_SECONDS = 30.0
_ROW_ID = 1
_MODEL_NAME_PATTERN = r"^[A-Za-z0-9._:/-]{1,100}$"


class PlatformSettings(BaseModel):
    llm_primary_model: str = Field(default=settings.GROQ_PRIMARY_MODEL, pattern=_MODEL_NAME_PATTERN)
    llm_fallback_model: str = Field(default=settings.GROQ_FALLBACK_MODEL, pattern=_MODEL_NAME_PATTERN)
    fallback_enabled: bool = True
    # Slow (5-30s) NVIDIA NIM tier, tried only after both Groq models fail.
    nim_fallback_enabled: bool = True
    nim_model: str = Field(default=settings.NIM_MODEL, pattern=_MODEL_NAME_PATTERN)
    rate_limit_per_minute: int = Field(default=settings.RATE_LIMIT_PER_MINUTE, ge=1, le=10000)
    guardrails_enabled: bool = True
    toxicity_threshold: float = Field(default=settings.GUARDRAILS_THRESHOLD, ge=0.05, le=1.0)
    prompt_injection_enabled: bool = True
    default_rag_mode: Literal["standard", "agentic"] = "standard"
    agentic_enabled: bool = True
    agentic_max_steps: int = Field(default=3, ge=1, le=8)
    top_k: int = Field(default=settings.TOP_K, ge=1, le=20)
    hybrid_search_enabled: bool = True
    rerank_enabled: bool = True
    signups_enabled: bool = True
    maintenance_mode: bool = False
    max_documents_per_chatbot: int = Field(default=50, ge=1, le=1000)


class PlatformSettingsUpdate(BaseModel):
    """Partial update; every field optional, same validation ranges, unknown keys rejected."""

    model_config = ConfigDict(extra="forbid")

    llm_primary_model: str | None = Field(default=None, pattern=_MODEL_NAME_PATTERN)
    llm_fallback_model: str | None = Field(default=None, pattern=_MODEL_NAME_PATTERN)
    fallback_enabled: bool | None = None
    nim_fallback_enabled: bool | None = None
    nim_model: str | None = Field(default=None, pattern=_MODEL_NAME_PATTERN)
    rate_limit_per_minute: int | None = Field(default=None, ge=1, le=10000)
    guardrails_enabled: bool | None = None
    toxicity_threshold: float | None = Field(default=None, ge=0.05, le=1.0)
    prompt_injection_enabled: bool | None = None
    default_rag_mode: Literal["standard", "agentic"] | None = None
    agentic_enabled: bool | None = None
    agentic_max_steps: int | None = Field(default=None, ge=1, le=8)
    top_k: int | None = Field(default=None, ge=1, le=20)
    hybrid_search_enabled: bool | None = None
    rerank_enabled: bool | None = None
    signups_enabled: bool | None = None
    maintenance_mode: bool | None = None
    max_documents_per_chatbot: int | None = Field(default=None, ge=1, le=1000)


_cache: dict = {"value": None, "expires": 0.0}


def invalidate_cache() -> None:
    _cache["value"] = None
    _cache["expires"] = 0.0


def _from_row(row: PlatformSettingRow | None) -> PlatformSettings:
    if row is None or not row.data:
        return PlatformSettings()
    known = {key: value for key, value in row.data.items() if key in PlatformSettings.model_fields}
    try:
        return PlatformSettings(**known)
    except ValidationError:
        logger.warning("Stored platform settings are invalid; falling back to defaults")
        return PlatformSettings()


async def _safe_rollback(db: AsyncSession) -> None:
    try:
        await db.rollback()
    except (SQLAlchemyError, OSError):
        logger.debug("Rollback after failed settings load failed", exc_info=True)


async def get_platform_settings(db: AsyncSession) -> PlatformSettings:
    cached = _cache["value"]
    if cached is not None and time.monotonic() < _cache["expires"]:
        return cached
    try:
        row = await db.get(PlatformSettingRow, _ROW_ID)
    except (SQLAlchemyError, OSError):
        logger.warning("Could not load platform settings; using defaults")
        await _safe_rollback(db)
        return cached or PlatformSettings()
    value = _from_row(row)
    _cache["value"] = value
    _cache["expires"] = time.monotonic() + CACHE_TTL_SECONDS
    return value


async def update_platform_settings(
    db: AsyncSession, patch: PlatformSettingsUpdate, *, actor: User
) -> PlatformSettings:
    """Apply a partial update and write an audit log entry with the {field: [old, new]} diff."""
    invalidate_cache()
    current = await get_platform_settings(db)
    changes = {
        key: [getattr(current, key), value]
        for key, value in patch.model_dump(exclude_none=True).items()
        if getattr(current, key) != value
    }
    if not changes:
        return current

    merged = current.model_copy(update={key: new for key, (_, new) in changes.items()})
    row = await db.get(PlatformSettingRow, _ROW_ID) or PlatformSettingRow(id=_ROW_ID)
    row.data = merged.model_dump()
    row.updated_at = datetime.now(UTC)
    db.add(row)
    add_audit_log(db, actor=actor, action="settings.update", target="platform_settings", details=changes)
    await db.commit()
    invalidate_cache()
    return merged
