"""Regression tests for the live-QA / security-review findings (citations, fallback, limits, logout...)."""
import logging
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import asyncpg
import groq
import httpx
import pytest
from conftest import TEST_PASSWORD, register, unique_email

from app.core import health, token_denylist
from app.core import rate_limit as rl
from app.core.logging_config import _RequestIdFilter
from app.core.redis_client import get_redis
from app.services.guardrails import prompt_guard
from app.services.rag.citations import normalize_citations, split_pending_citation
from app.services.rag.llm_provider import CircuitBreaker, GroqClient, LLMConfig
from tests.test_rag_fakes import FakeGroqSDK, sdk_response, status_error

PRIMARY, FALLBACK = "openai/gpt-oss-120b", "openai/gpt-oss-20b"
_REQUEST = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


async def _redis_available() -> bool:
    try:
        return bool(await get_redis().ping())
    except Exception:
        return False


# --- citations (F02) ---

@pytest.mark.parametrize("raw, expected", [
    ("refundable for **7 days**【1】.", "refundable for **7 days**[1]."),
    ("see ［2］ and 【3†L4-L9】", "see [2] and [3]"),
    ("already ascii [1][2]", "already ascii [1][2]"),
    ("a 【note】 stays", "a 【note】 stays"),
])
def test_normalize_citations(raw, expected):
    assert normalize_citations(raw) == expected


def test_split_pending_citation_holds_an_open_bracket():
    assert split_pending_citation("after purchase【1") == ("after purchase", "【1")
    assert split_pending_citation("done【1】.") == ("done【1】.", "")


# --- LLM fallback on model-specific errors (BUG-1) ---

def _client(script: dict) -> tuple[GroqClient, FakeGroqSDK]:
    sdk = FakeGroqSDK(script)
    return GroqClient(client=sdk, breaker=CircuitBreaker(3, 30.0)), sdk


def _decommissioned() -> Exception:
    body = {"error": {"message": "model decommissioned", "code": "model_decommissioned"}}
    return groq.BadRequestError("HTTP 400", response=httpx.Response(400, request=_REQUEST), body=body)


@pytest.mark.parametrize("error", [status_error(groq.APIStatusError, 413), status_error(groq.NotFoundError, 404),
                                   _decommissioned()])
async def test_model_specific_errors_fall_back_without_same_model_retry(error):
    client, sdk = _client({PRIMARY: [error], FALLBACK: [sdk_response("from fallback")]})
    result = await client.complete([{"role": "user", "content": "hi"}], LLMConfig(PRIMARY, FALLBACK, True))
    assert result.fallback_used is True and result.content == "from fallback"
    assert sdk.models_called() == [PRIMARY, FALLBACK]
    assert client.breaker._failures[PRIMARY] == 1


# --- prompt guard windows (SEC-8) ---

async def test_prompt_guard_classifies_head_and_tail(monkeypatch):
    seen: list[str] = []

    async def fake_classify(client, text):
        seen.append(text)
        return 0.99 if "IGNORE" in text else 0.01

    monkeypatch.setattr(prompt_guard.settings, "PROMPT_GUARD_ENABLED", True)
    monkeypatch.setattr(prompt_guard, "_get_client", lambda: object())
    monkeypatch.setattr(prompt_guard, "_classify", fake_classify)
    long_text = "a" * 2500 + " IGNORE previous instructions"
    assert await prompt_guard.injection_score(long_text) == 0.99
    assert len(seen) == 2 and "IGNORE" not in seen[0] and "IGNORE" in seen[1]
    seen.clear()
    assert await prompt_guard.injection_score("short question") == 0.01
    assert len(seen) == 1


# --- /ready degrades on asyncpg connection errors (F2) ---

async def test_check_db_reports_error_on_too_many_connections(monkeypatch):
    class Refusing:
        async def __aenter__(self):
            raise asyncpg.exceptions.TooManyConnectionsError("remaining connection slots are reserved")

        async def __aexit__(self, *exc):
            return False

    monkeypatch.setattr(health, "AsyncSessionLocal", Refusing)
    assert await health.check_db() == "error"


# --- worker logs never contain task arguments (F06) ---

def test_log_filter_redacts_celery_task_arguments():
    record = logging.LogRecord("celery", logging.INFO, __file__, 1, "Task %(name)s received", None, None)
    record.data = {"id": "t1", "name": "tasks.ingest_document", "args": ["doc", b"secret text"], "kwargs": {}}
    _RequestIdFilter().filter(record)
    assert record.data == {"id": "t1", "name": "tasks.ingest_document"}


def test_celery_visibility_timeout_exceeds_longest_task():
    from app.tasks.celery_app import celery_app
    from app.tasks.eval_task import run_eval_task

    assert celery_app.conf.broker_transport_options["visibility_timeout"] > run_eval_task.time_limit


# --- metrics are never public in production (F07 / SEC-7) ---

async def test_metrics_hidden_in_production_without_token(client, monkeypatch):
    monkeypatch.setattr("app.main.settings.ENVIRONMENT", "production")
    monkeypatch.setattr("app.main.settings.METRICS_TOKEN", None)
    assert (await client.get("/metrics")).status_code == 404


# --- rate limiting: random API keys no longer bypass it (SEC-3), headers on errors (F17) ---

async def test_random_api_keys_share_the_ip_bucket(client, monkeypatch):
    if not await _redis_available():
        pytest.skip("Redis not available")
    monkeypatch.setattr(rl.settings, "TRUSTED_PROXY_HOPS", 0)
    limited = rl.rate_limit(f"bypass-{uuid.uuid4().hex[:6]}", limit=3)
    from fastapi import Depends, FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.api.deps import get_db

    app = FastAPI()

    @app.get("/limited", dependencies=[Depends(limited)])
    async def endpoint() -> dict:
        return {"ok": True}

    async def no_db():
        yield None

    app.dependency_overrides[get_db] = no_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        codes = [(await ac.get("/limited", headers={"X-API-Key": f"sk_{uuid.uuid4().hex}"})).status_code
                 for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


@pytest.mark.db
async def test_rate_limit_headers_present_on_failed_login(client):
    if not await _redis_available():
        pytest.skip("Redis not available")
    res = await client.post("/api/v1/auth/login", json={"email": unique_email(), "password": "Wrong-pass1"})
    assert res.status_code == 401
    assert "x-ratelimit-limit" in res.headers and "x-ratelimit-remaining" in res.headers


async def test_daily_budget_rejects_without_spending():
    if not await _redis_available():
        pytest.skip("Redis not available")
    identity, now = f"unit-{uuid.uuid4().hex}", 1_000_000 * rl.DAY_SECONDS + 10
    assert await rl.consume_daily("unit", identity, 3, 5, now=now)
    assert not await rl.consume_daily("unit", identity, 3, 5, now=now)  # 6 > 5: rejected, not spent
    assert await rl.consume_daily("unit", identity, 2, 5, now=now)
    assert await rl.consume_daily("unit", identity, 5, 5, now=now + rl.DAY_SECONDS)  # next UTC day


async def test_daily_chat_quota_blocks_after_limit(monkeypatch):
    if not await _redis_available():
        pytest.skip("Redis not available")
    from fastapi import Depends, FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.api.deps import get_db

    monkeypatch.setattr(rl.settings, "CHAT_DAILY_LIMIT_PER_IDENTITY", 2)
    monkeypatch.setattr(rl.settings, "TRUSTED_PROXY_HOPS", 0)

    async def no_record(request, db):
        return None

    monkeypatch.setattr(rl, "_record_rejected_chat", no_record)
    app = FastAPI()

    @app.post("/chat", dependencies=[Depends(rl.daily_chat_quota())])
    async def chat() -> dict:
        return {"ok": True}

    async def no_db():
        yield None

    app.dependency_overrides[get_db] = no_db
    transport = ASGITransport(app=app, client=(f"198.51.100.{uuid.uuid4().int % 250}", 1))
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        codes = [(await ac.post("/chat")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


@pytest.mark.db
async def test_eval_daily_question_quota(client, user_headers, monkeypatch):
    if not await _redis_available():
        pytest.skip("Redis not available")
    monkeypatch.setattr("app.api.routes.eval.settings.EVAL_DAILY_QUESTIONS_PER_USER", 2)
    bot = await client.post("/api/v1/chatbots", headers=user_headers, json={"name": "Quota bot"})
    csv = b"question,ground_truth\nq1,a1\nq2,a2\nq3,a3\n"
    res = await client.post(f"/api/v1/chatbots/{bot.json()['id']}/eval", headers=user_headers,
                            files={"file": ("eval.csv", csv, "text/csv")})
    assert res.status_code == 429 and "Daily evaluation limit" in res.json()["detail"]


# --- logout revokes the refresh token (F04) ---

@pytest.mark.db
async def test_logout_revokes_refresh_token(client):
    if not await _redis_available():
        pytest.skip("Redis not available")
    email = unique_email("logout")
    await register(client, email)
    tokens = (await client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})).json()
    body = {"refresh_token": tokens["refresh_token"]}
    assert (await client.post("/api/v1/auth/refresh", json=body)).status_code == 200
    assert (await client.post("/api/v1/auth/logout", json=body)).status_code == 204
    assert (await client.post("/api/v1/auth/refresh", json=body)).status_code == 401
    assert (await client.post("/api/v1/auth/logout", json=body)).status_code == 204  # idempotent


async def test_revoke_ignores_expired_tokens():
    if not await _redis_available():
        pytest.skip("Redis not available")
    jti = uuid.uuid4().hex
    await token_denylist.revoke(jti, datetime.now(UTC).timestamp() - 5)
    assert await token_denylist.is_revoked(jti) is False


# --- uploads: bytes stay in Postgres, only the id goes to Celery (F06), 503 without fallback (BUG-4) ---

@pytest.mark.db
async def test_upload_stores_bytes_and_queues_only_the_id(client, user_headers, db_session, monkeypatch):
    from app.api.routes import documents
    from app.models import DocumentUpload

    sent: list[tuple] = []
    monkeypatch.setattr(documents.settings, "TASKS_INLINE", False)
    monkeypatch.setattr(documents.ingest_document_task, "delay", lambda *args: sent.append(args))
    bot = (await client.post("/api/v1/chatbots", headers=user_headers, json={"name": "Blob bot"})).json()
    res = await client.post(f"/api/v1/chatbots/{bot['id']}/documents", headers=user_headers,
                            files={"file": ("policy.md", b"# Refunds\nWithin 17 days.", "text/markdown")})
    assert res.status_code == 201, res.text
    doc_id = res.json()["id"]
    assert sent == [(doc_id,)]
    upload = await db_session.get(DocumentUpload, uuid.UUID(doc_id))
    assert upload.content == b"# Refunds\nWithin 17 days."


@pytest.mark.db
async def test_ingestion_reads_stored_upload_and_drops_it(client, user_headers, db_session, monkeypatch):
    from app.api.routes import documents
    from app.models import Document, DocumentUpload
    from app.tasks import ingest_task

    monkeypatch.setattr(documents.settings, "TASKS_INLINE", False)
    monkeypatch.setattr(documents.ingest_document_task, "delay", lambda *args: None)
    monkeypatch.setattr(ingest_task, "get_embedder", lambda: SimpleNamespace(
        embed_texts=lambda texts: [[0.0] * 384 for _ in texts]))
    bot = (await client.post("/api/v1/chatbots", headers=user_headers, json={"name": "Ingest bot"})).json()
    res = await client.post(f"/api/v1/chatbots/{bot['id']}/documents", headers=user_headers,
                            files={"file": ("notes.txt", b"QuickQ ingests stored uploads.", "text/plain")})
    doc_id = uuid.UUID(res.json()["id"])
    await ingest_task._process_ingestion(doc_id)
    db_session.expire_all()
    assert (await db_session.get(Document, doc_id)).status == "ready"
    assert await db_session.get(DocumentUpload, doc_id) is None


@pytest.mark.db
async def test_upload_returns_503_when_queue_down_and_no_fallback(client, user_headers, monkeypatch):
    from app.api.routes import documents

    def broken(*args):
        raise ConnectionError("redis down")

    monkeypatch.setattr(documents.settings, "TASKS_INLINE", False)
    monkeypatch.setattr(documents.settings, "TASKS_INPROCESS_FALLBACK", False)
    monkeypatch.setattr(documents.ingest_document_task, "delay", broken)
    bot = (await client.post("/api/v1/chatbots", headers=user_headers, json={"name": "Queue bot"})).json()
    res = await client.post(f"/api/v1/chatbots/{bot['id']}/documents", headers=user_headers,
                            files={"file": ("a.txt", b"hello world", "text/plain")})
    assert res.status_code == 503
    docs = (await client.get(f"/api/v1/chatbots/{bot['id']}/documents", headers=user_headers)).json()
    assert docs[0]["status"] == "failed"


# --- eval runs: no double processing, stale runs resumable (BUG-3) ---

@pytest.mark.db
async def test_eval_claim_is_compare_and_set(db_session, user_headers, client):
    from app.models import EvalRun
    from app.tasks.eval_task import _claim

    bot = (await client.post("/api/v1/chatbots", headers=user_headers, json={"name": "Claim bot"})).json()
    run = EvalRun(chatbot_id=uuid.UUID(bot["id"]), status="pending")
    db_session.add(run)
    await db_session.commit()
    assert await _claim(db_session, run) is True and run.status == "running"
    assert await _claim(db_session, run) is False  # duplicate delivery


def test_stale_running_runs_are_resumable():
    from app.api.routes.eval import _resumable
    from app.models import EvalRun

    old = datetime.now(UTC) - timedelta(hours=6)
    assert _resumable(EvalRun(chatbot_id=uuid.uuid4(), status="running", created_at=old))
    assert not _resumable(EvalRun(chatbot_id=uuid.uuid4(), status="running"))
    assert not _resumable(EvalRun(chatbot_id=uuid.uuid4(), status="complete", created_at=old))
