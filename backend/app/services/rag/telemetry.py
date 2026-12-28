"""Never-raising bridge from the RAG pipeline to Prometheus metrics and the query_logs table."""
import logging
import uuid

from app.core import metrics
from app.services.usage import record_query

logger = logging.getLogger(__name__)


def observe_query(mode: str, status: str, latency_ms: float, fallback_used: bool,
                  prompt_tokens: int, completion_tokens: int, guardrail_stage: str | None,
                  provider: str | None = None) -> None:
    try:
        metrics.RAG_QUERIES_TOTAL.labels(mode=mode, status=status).inc()
        metrics.RAG_LATENCY_SECONDS.labels(mode=mode).observe(latency_ms / 1000.0)
        if fallback_used:
            metrics.LLM_FALLBACK_TOTAL.inc()
        if provider:
            metrics.LLM_PROVIDER_TOTAL.labels(provider=provider).inc()
        if guardrail_stage:
            metrics.GUARDRAIL_BLOCKS_TOTAL.labels(stage=guardrail_stage).inc()
        if prompt_tokens > 0:
            metrics.LLM_TOKENS_TOTAL.labels(kind="prompt").inc(prompt_tokens)
        if completion_tokens > 0:
            metrics.LLM_TOKENS_TOTAL.labels(kind="completion").inc(completion_tokens)
    except Exception as exc:
        logger.warning("Failed to update RAG metrics: %s", type(exc).__name__)


async def log_query(db, *, chatbot_id: uuid.UUID, user_id: uuid.UUID | None, channel: str, mode: str,
                    status: str, latency_ms: float, model: str | None, provider: str | None, fallback_used: bool,
                    prompt_tokens: int, completion_tokens: int, retrieved_chunks: int,
                    guardrail_reason: str | None, error: str | None) -> None:
    try:
        await record_query(
            db, chatbot_id=chatbot_id, user_id=user_id, channel=channel, mode=mode, status=status,
            latency_ms=latency_ms, model=model, provider=provider, fallback_used=fallback_used, prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens, retrieved_chunks=retrieved_chunks,
            guardrail_reason=guardrail_reason, error=error,
        )
    except Exception as exc:
        logger.warning("Failed to record query usage: %s", type(exc).__name__)
