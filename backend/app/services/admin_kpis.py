"""Admin dashboard KPIs computed from query_logs and core tables (PostgreSQL SQL)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.schemas.admin import KpiRange

RANGES: dict[str, tuple[timedelta, timedelta]] = {
    # range: (window length, timeseries bucket width)
    "24h": (timedelta(hours=24), timedelta(hours=1)),
    "7d": (timedelta(days=7), timedelta(hours=6)),
    "30d": (timedelta(days=30), timedelta(days=1)),
}
_BIN_ORIGIN = datetime(2000, 1, 1, tzinfo=UTC)

# Groq list prices, USD per 1M tokens (input, output) - https://groq.com/pricing.
# Used only for the "estimated cost" KPI; unknown models are priced like the primary model.
# NIM (build.nvidia.com free endpoints) is not billed per token, so it is priced at 0.
MODEL_PRICING_PER_MTOK: dict[str, tuple[float, float]] = {
    "openai/gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-20b": (0.075, 0.30),
    settings.NIM_MODEL: (0.0, 0.0),
}

_TOTALS_SQL = text("""
    SELECT
      (SELECT count(*) FROM users) AS users,
      (SELECT count(*) FROM users WHERE is_active) AS active_users,
      (SELECT count(*) FROM chatbots) AS chatbots,
      (SELECT count(*) FROM documents) AS documents,
      (SELECT count(*) FROM chunks) AS chunks,
      (SELECT count(*) FROM query_logs WHERE status <> 'rate_limited') AS queries
""")

_WINDOW_SQL = text("""
    SELECT
      count(*) FILTER (WHERE status <> 'rate_limited') AS queries,
      count(DISTINCT user_id) AS unique_users,
      avg(latency_ms) FILTER (WHERE status = 'ok') AS avg_latency_ms,
      percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms) FILTER (WHERE status = 'ok') AS p50,
      percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) FILTER (WHERE status = 'ok') AS p95,
      count(*) FILTER (WHERE status = 'error') AS errors,
      count(*) FILTER (WHERE status IN ('blocked_input', 'blocked_output')) AS blocked,
      count(*) FILTER (WHERE fallback_used) AS fallbacks,
      count(*) FILTER (WHERE status = 'ok') AS ok_count,
      count(*) FILTER (WHERE status = 'rate_limited') AS rate_limited,
      coalesce(sum(prompt_tokens), 0) AS prompt_tokens,
      coalesce(sum(completion_tokens), 0) AS completion_tokens
    FROM query_logs
    WHERE created_at >= :start
""")

_TOKENS_BY_MODEL_SQL = text("""
    SELECT coalesce(model, '') AS model, coalesce(sum(prompt_tokens), 0) AS p, coalesce(sum(completion_tokens), 0) AS c
    FROM query_logs WHERE created_at >= :start GROUP BY model
""")

_TIMESERIES_SQL = text("""
    SELECT
      date_bin(:step, created_at, :origin) AS bucket,
      count(*) FILTER (WHERE status <> 'rate_limited') AS queries,
      count(*) FILTER (WHERE status = 'error') AS errors,
      count(*) FILTER (WHERE status IN ('blocked_input', 'blocked_output')) AS blocked,
      percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) FILTER (WHERE status = 'ok') AS p95
    FROM query_logs
    WHERE created_at >= :start
    GROUP BY 1 ORDER BY 1
""")

_BY_MODE_SQL = text("""
    SELECT mode, count(*) FROM query_logs
    WHERE created_at >= :start AND status <> 'rate_limited' GROUP BY mode
""")

_BY_PROVIDER_SQL = text("""
    SELECT provider, count(*) FROM query_logs
    WHERE created_at >= :start AND status <> 'rate_limited' AND provider IS NOT NULL GROUP BY provider
""")

_BY_CHANNEL_SQL = text("""
    SELECT channel, count(*) FROM query_logs
    WHERE created_at >= :start AND status <> 'rate_limited' GROUP BY channel
""")

_TOP_CHATBOTS_SQL = text("""
    SELECT c.id, c.name, count(q.id) AS queries
    FROM query_logs q JOIN chatbots c ON c.id = q.chatbot_id
    WHERE q.created_at >= :start AND q.status <> 'rate_limited'
    GROUP BY c.id, c.name ORDER BY queries DESC LIMIT 5
""")

_LATEST_EVAL_SQL = text("""
    SELECT r.chatbot_id, c.name, avg(e.faithfulness), avg(e.answer_relevancy),
           avg(e.context_precision), avg(e.context_recall), r.created_at
    FROM eval_runs r
    JOIN chatbots c ON c.id = r.chatbot_id
    JOIN eval_results e ON e.eval_run_id = r.id
    WHERE r.id = (
        SELECT id FROM eval_runs WHERE status = 'complete'
        ORDER BY coalesce(completed_at, created_at) DESC LIMIT 1
    )
    GROUP BY r.chatbot_id, c.name, r.created_at
""")


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(float(value), digits)


def _ratio(part: int, whole: int) -> float:
    return round(part / whole, 4) if whole else 0.0


def estimate_cost_usd(tokens_by_model: list[tuple[str, int, int]]) -> float:
    default = MODEL_PRICING_PER_MTOK.get(settings.GROQ_PRIMARY_MODEL, (0.59, 0.79))
    total = 0.0
    for model, prompt_tokens, completion_tokens in tokens_by_model:
        input_price, output_price = MODEL_PRICING_PER_MTOK.get(model, default)
        total += prompt_tokens / 1_000_000 * input_price + completion_tokens / 1_000_000 * output_price
    return round(total, 4)


def bucket_starts(start: datetime, end: datetime, width: timedelta) -> list[datetime]:
    """All bucket starts (aligned like postgres date_bin with _BIN_ORIGIN) covering [start, end]."""
    first = _BIN_ORIGIN + ((start - _BIN_ORIGIN) // width) * width
    buckets = []
    current = first
    while current <= end:
        buckets.append(current)
        current += width
    return buckets


async def _totals(db: AsyncSession) -> dict:
    row = (await db.execute(_TOTALS_SQL)).mappings().one()
    return {key: int(value) for key, value in row.items()}


async def _window(db: AsyncSession, start: datetime) -> dict:
    row = (await db.execute(_WINDOW_SQL, {"start": start})).mappings().one()
    tokens = (await db.execute(_TOKENS_BY_MODEL_SQL, {"start": start})).all()
    queries = int(row["queries"])
    return {
        "queries": queries,
        "unique_users": int(row["unique_users"]),
        "avg_latency_ms": _round(row["avg_latency_ms"]),
        "p50_latency_ms": _round(row["p50"]),
        "p95_latency_ms": _round(row["p95"]),
        "error_rate": _ratio(int(row["errors"]), queries),
        "guardrail_blocks": int(row["blocked"]),
        "fallback_rate": _ratio(int(row["fallbacks"]), int(row["ok_count"])),
        "rate_limited": int(row["rate_limited"]),
        "prompt_tokens": int(row["prompt_tokens"]),
        "completion_tokens": int(row["completion_tokens"]),
        "est_cost_usd": estimate_cost_usd([(m, int(p), int(c)) for m, p, c in tokens]),
    }


async def _timeseries(db: AsyncSession, start: datetime, end: datetime, kpi_range: str) -> list[dict]:
    width = RANGES[kpi_range][1]
    params = {"start": start, "step": width, "origin": _BIN_ORIGIN}
    rows = {row["bucket"]: row for row in (await db.execute(_TIMESERIES_SQL, params)).mappings()}
    series = []
    for bucket in bucket_starts(start, end, width):
        row = rows.get(bucket)
        series.append({
            "bucket": bucket,
            "queries": int(row["queries"]) if row else 0,
            "errors": int(row["errors"]) if row else 0,
            "blocked": int(row["blocked"]) if row else 0,
            "p95_latency_ms": _round(row["p95"]) if row else None,
        })
    return series


async def _counts(db: AsyncSession, sql, start: datetime, keys: tuple[str, ...]) -> dict[str, int]:
    counts = {key: 0 for key in keys}
    for name, count in (await db.execute(sql, {"start": start})).all():
        if name in counts:
            counts[name] = int(count)
    return counts


async def _latest_eval(db: AsyncSession) -> dict | None:
    row = (await db.execute(_LATEST_EVAL_SQL)).first()
    if row is None:
        return None
    chatbot_id, name, faith, relevancy, precision, recall, created_at = row
    return {
        "chatbot_id": chatbot_id,
        "chatbot_name": name,
        "faithfulness": _round(faith, 3),
        "answer_relevancy": _round(relevancy, 3),
        "context_precision": _round(precision, 3),
        "context_recall": _round(recall, 3),
        "created_at": created_at,
    }


async def compute_kpis(db: AsyncSession, kpi_range: KpiRange) -> dict:
    end = datetime.now(UTC)
    start = end - RANGES[kpi_range][0]
    top = (await db.execute(_TOP_CHATBOTS_SQL, {"start": start})).all()
    return {
        "range": kpi_range,
        "totals": await _totals(db),
        "window": await _window(db, start),
        "timeseries": await _timeseries(db, start, end, kpi_range),
        "by_mode": await _counts(db, _BY_MODE_SQL, start, ("standard", "agentic")),
        "by_channel": await _counts(db, _BY_CHANNEL_SQL, start, ("web", "api")),
        "by_provider": await _counts(db, _BY_PROVIDER_SQL, start, ("groq", "nim")),
        "top_chatbots": [{"id": cid, "name": name, "queries": int(q)} for cid, name, q in top],
        "latest_eval": await _latest_eval(db),
    }
