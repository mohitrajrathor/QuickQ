"""Prometheus metrics. Exposed at GET /metrics. The RAG pipeline imports and increments these."""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

HTTP_REQUESTS_TOTAL = Counter(
    "quickq_http_requests_total",
    "HTTP requests by method, route template and status code",
    ["method", "route", "status"],
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "quickq_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
RAG_QUERIES_TOTAL = Counter(
    "quickq_rag_queries_total",
    "RAG chat queries by mode and outcome status",
    ["mode", "status"],
)
RAG_LATENCY_SECONDS = Histogram(
    "quickq_rag_latency_seconds",
    "End-to-end RAG answer latency in seconds",
    ["mode"],
    buckets=(0.25, 0.5, 1, 1.5, 2, 3, 5, 8, 13, 20, 30),
)
LLM_FALLBACK_TOTAL = Counter(
    "quickq_llm_fallback_total",
    "Times the fallback LLM model was used because the primary failed",
)
LLM_PROVIDER_TOTAL = Counter(
    "quickq_llm_provider_total",
    "Chat requests by the LLM provider that served them (groq|nim)",
    ["provider"],
)
GUARDRAIL_BLOCKS_TOTAL = Counter(
    "quickq_guardrail_blocks_total",
    "Guardrail blocks by stage (input|output)",
    ["stage"],
)
LLM_TOKENS_TOTAL = Counter(
    "quickq_llm_tokens_total",
    "LLM tokens consumed by kind (prompt|completion)",
    ["kind"],
)
RATE_LIMITED_TOTAL = Counter(
    "quickq_rate_limited_total",
    "Requests rejected by the rate limiter, by scope",
    ["scope"],
)


def render_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
