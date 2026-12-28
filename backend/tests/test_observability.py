import json
import logging

import pytest

from app.core import logging_config
from app.core.logging_config import request_id_ctx


async def test_health_is_liveness_only(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert "x-process-time" in response.headers


async def test_request_id_generated_and_propagated(client):
    generated = await client.get("/health")
    assert len(generated.headers["x-request-id"]) == 32
    echoed = await client.get("/health", headers={"X-Request-ID": "trace-abc-123"})
    assert echoed.headers["x-request-id"] == "trace-abc-123"
    sanitized = await client.get("/health", headers={"X-Request-ID": "bad id\nwith newline"})
    assert sanitized.headers["x-request-id"] != "bad id\nwith newline"


async def test_metrics_exposes_quickq_series_with_route_templates(client):
    await client.get("/health")
    await client.get("/api/v1/admin/users/00000000-0000-0000-0000-000000000000")
    response = await client.get("/metrics")
    assert response.status_code == 200
    body = response.text
    for name in (
        "quickq_http_requests_total",
        "quickq_http_request_duration_seconds",
        "quickq_rag_queries_total",
        "quickq_rag_latency_seconds",
        "quickq_llm_fallback_total",
        "quickq_guardrail_blocks_total",
        "quickq_llm_tokens_total",
    ):
        assert name in body
    assert 'route="/health"' in body
    assert 'route="/api/v1/admin/users/{user_id}"' in body  # templated, no raw ids (low cardinality)
    assert "00000000-0000-0000-0000-000000000000" not in body


async def test_metrics_token(client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "METRICS_TOKEN", "s3cret")
    assert (await client.get("/metrics")).status_code == 401
    assert (await client.get("/metrics", headers={"Authorization": "Bearer s3cret"})).status_code == 200


async def test_unhandled_errors_return_json_500_with_request_id():
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.core.middleware import RequestContextMiddleware

    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret internals")

    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as ac:
        response = await ac.get("/boom", headers={"X-Request-ID": "req-500"})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error", "request_id": "req-500"}
    assert "secret internals" not in response.text


def test_json_log_lines_include_request_id_and_severity(monkeypatch):
    monkeypatch.setattr(logging_config.settings, "LOG_JSON", True)
    formatter = logging_config._build_formatter()
    log_filter = logging_config._RequestIdFilter()
    token = request_id_ctx.set("rid-42")
    try:
        record = logging.LogRecord("quickq", logging.INFO, __file__, 1, "hello", None, None)
        record.route = "/x"
        log_filter.filter(record)
        payload = json.loads(formatter.format(record))
    finally:
        request_id_ctx.reset(token)
    assert payload["request_id"] == "rid-42"
    assert payload["severity"] == "INFO"
    assert payload["message"] == "hello"
    assert payload["route"] == "/x"


@pytest.mark.db
async def test_ready_checks_db_and_redis(client):
    response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok", "redis": "ok",
                               "llm": {"groq": "unconfigured", "nim": "unconfigured"}}


async def test_ready_reports_degraded_without_db(client, monkeypatch):
    from app.core import health

    async def down() -> str:
        return "error"

    monkeypatch.setattr(health, "check_db", down)
    response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json()["db"] == "error"
