"""Prompt-injection classification with Llama Prompt Guard 2 on Groq.

Runs after the cheap heuristics. Fails open (returns None) on any error or timeout so a
classifier outage never blocks chat - the heuristics still apply.
"""
import asyncio
import logging

from groq import AsyncGroq, GroqError

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: AsyncGroq | None = None


def _get_client() -> AsyncGroq | None:
    global _client
    if _client is None and settings.GROQ_API_KEY:
        _client = AsyncGroq(api_key=settings.GROQ_API_KEY, timeout=settings.PROMPT_GUARD_TIMEOUT_SECONDS, max_retries=0)
    return _client


_WINDOW_CHARS = 2000  # ~512 tokens, Prompt Guard 2's context window


def _windows(text: str) -> list[str]:
    """Head and tail windows, so a payload placed after the first window is still classified.
    Chat messages are capped at 4000 chars, so two windows cover the whole message."""
    if len(text) <= _WINDOW_CHARS:
        return [text]
    return [text[:_WINDOW_CHARS], text[-_WINDOW_CHARS:]]


async def _classify(client: AsyncGroq, text: str) -> float:
    response = await asyncio.wait_for(
        client.chat.completions.create(model=settings.PROMPT_GUARD_MODEL, messages=[{"role": "user", "content": text}]),
        timeout=settings.PROMPT_GUARD_TIMEOUT_SECONDS + 1,
    )
    return float((response.choices[0].message.content or "").strip())


async def injection_score(text: str) -> float | None:
    """Probability (0..1) that text is a prompt-injection/jailbreak attempt, or None if unavailable.
    Long messages are classified in two windows (one extra call only when over the window size)."""
    client = _get_client()
    if not settings.PROMPT_GUARD_ENABLED or client is None:
        return None
    try:
        scores = [await _classify(client, window) for window in _windows(text)]
    except (TimeoutError, GroqError, ValueError, IndexError) as exc:
        logger.warning("prompt guard unavailable, failing open", extra={"error": type(exc).__name__})
        return None
    return max(scores)
