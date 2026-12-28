import uuid
from datetime import UTC, datetime, timedelta

import pytest
from conftest import ADMIN_EMAIL, register, unique_email
from sqlmodel import delete, select

from app.models import AuditLog, Chatbot, EvalResult, EvalRun, QueryLog, User
from app.services.admin_kpis import bucket_starts, estimate_cost_usd
from app.services.usage import record_query


def test_estimate_cost_uses_groq_price_table():
    cost = estimate_cost_usd([("openai/gpt-oss-120b", 1_000_000, 1_000_000), ("openai/gpt-oss-20b", 1_000_000, 0)])
    assert cost == pytest.approx(0.15 + 0.60 + 0.075)


def test_bucket_starts_cover_window():
    end = datetime(2026, 1, 2, 12, 30, tzinfo=UTC)
    buckets = bucket_starts(end - timedelta(hours=24), end, timedelta(hours=1))
    assert len(buckets) == 25
    assert buckets[0] == datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    assert all(b.minute == 0 for b in buckets)


async def test_record_query_never_raises():
    class BrokenSession:
        def add(self, _):
            raise RuntimeError("db down")

        async def rollback(self):
            raise RuntimeError("still down")

    await record_query(
        BrokenSession(), chatbot_id=None, user_id=None, channel="web", mode="standard", status="ok",
        latency_ms=1.0, model=None, fallback_used=False, prompt_tokens=0, completion_tokens=0,
        retrieved_chunks=0, guardrail_reason=None, error=None,
    )




async def _seed_bot_with_logs(db_session, latencies: list[float]) -> Chatbot:
    owner = User(email=unique_email("kpi_owner"), password_hash="x")
    db_session.add(owner)
    await db_session.commit()
    chatbot = Chatbot(user_id=owner.id, name=f"KPI Bot {uuid.uuid4().hex[:4]}")
    db_session.add(chatbot)
    await db_session.commit()
    for index, latency in enumerate(latencies):
        await record_query(
            db_session, chatbot_id=chatbot.id, user_id=owner.id, channel="api" if index % 2 else "web",
            mode="agentic" if index < 3 else "standard", status="ok", latency_ms=latency,
            model="openai/gpt-oss-120b", fallback_used=index == 0, provider="nim" if index == 0 else "groq",
            prompt_tokens=100, completion_tokens=50,
            retrieved_chunks=5, guardrail_reason=None, error=None,
        )
    for status, reason in (("blocked_input", "toxicity"), ("error", None), ("rate_limited", None)):
        await record_query(
            db_session, chatbot_id=chatbot.id, user_id=None, channel="web", mode="standard", status=status,
            latency_ms=5.0, model=None, fallback_used=False, prompt_tokens=0, completion_tokens=0,
            retrieved_chunks=0, guardrail_reason=reason, error="boom" if status == "error" else None,
        )
    return chatbot


@pytest.fixture
async def isolated_query_logs(db_session):
    """KPI assertions need a clean query_logs/eval table."""
    await db_session.execute(delete(QueryLog))
    await db_session.execute(delete(EvalResult))
    await db_session.execute(delete(EvalRun))
    await db_session.commit()
    yield


@pytest.mark.db
async def test_admin_endpoints_forbidden_for_regular_users(client, user_headers):
    for path in ("/kpis", "/users", "/chatbots", "/settings", "/query-logs", "/audit-logs", "/system"):
        response = await client.get(f"/api/v1/admin{path}", headers=user_headers)
        assert response.status_code == 403, path


@pytest.mark.db
async def test_kpis_compute_percentiles_rates_and_breakdowns(client, admin_headers, db_session, isolated_query_logs):
    latencies = [float(ms) for ms in range(100, 1100, 100)]  # 100..1000
    chatbot = await _seed_bot_with_logs(db_session, latencies)
    run = EvalRun(chatbot_id=chatbot.id, status="complete", completed_at=datetime.now(UTC))
    db_session.add(run)
    await db_session.commit()
    for faith in (0.8, 1.0):
        db_session.add(EvalResult(eval_run_id=run.id, question="q", ground_truth="g", faithfulness=faith,
                                  answer_relevancy=0.9, context_precision=0.7, context_recall=0.6))
    await db_session.commit()

    response = await client.get("/api/v1/admin/kpis", params={"range": "24h"}, headers=admin_headers)
    assert response.status_code == 200, response.text
    data = response.json()
    window = data["window"]
    assert data["range"] == "24h"
    assert window["queries"] == 12  # 10 ok + blocked + error (rate_limited excluded)
    assert window["rate_limited"] == 1
    assert window["guardrail_blocks"] == 1
    assert window["p50_latency_ms"] == pytest.approx(550.0)
    assert window["p95_latency_ms"] == pytest.approx(955.0)
    assert window["avg_latency_ms"] == pytest.approx(550.0)
    assert window["error_rate"] == pytest.approx(1 / 12, abs=1e-4)
    assert window["fallback_rate"] == pytest.approx(0.1)
    assert window["prompt_tokens"] == 1000 and window["completion_tokens"] == 500
    assert window["est_cost_usd"] == pytest.approx((1000 * 0.15 + 500 * 0.60) / 1_000_000, abs=1e-4)
    assert data["by_mode"] == {"standard": 9, "agentic": 3}
    assert data["by_channel"] == {"web": 7, "api": 5}
    assert data["by_provider"] == {"groq": 9, "nim": 1}  # provider-less blocked/error rows excluded
    assert data["top_chatbots"][0]["id"] == str(chatbot.id)
    assert sum(b["queries"] for b in data["timeseries"]) == 12
    assert len(data["timeseries"]) >= 24
    assert data["latest_eval"]["faithfulness"] == pytest.approx(0.9)
    assert data["latest_eval"]["chatbot_name"] == chatbot.name
    assert data["totals"]["users"] >= 1

    for kpi_range in ("7d", "30d"):
        assert (await client.get("/api/v1/admin/kpis", params={"range": kpi_range}, headers=admin_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/kpis", params={"range": "1y"}, headers=admin_headers)).status_code == 422


@pytest.mark.db
async def test_kpis_empty_window(client, admin_headers, isolated_query_logs):
    data = (await client.get("/api/v1/admin/kpis", headers=admin_headers)).json()
    assert data["window"]["queries"] == 0
    assert data["window"]["p95_latency_ms"] is None
    assert data["window"]["error_rate"] == 0.0
    assert data["latest_eval"] is None


@pytest.mark.db
async def test_user_management_and_audit(client, admin_headers, db_session):
    email = unique_email("managed")
    await register(client, email)

    listing = (await client.get("/api/v1/admin/users", params={"search": email[:12]}, headers=admin_headers)).json()
    assert listing["total"] >= 1
    target = next(item for item in listing["items"] if item["email"] == email)
    assert {"chatbots", "queries", "is_admin"} <= set(target)

    patched = await client.patch(f"/api/v1/admin/users/{target['id']}", headers=admin_headers, json={"is_active": False})
    assert patched.status_code == 200 and patched.json()["is_active"] is False

    admin = (await db_session.execute(select(User).where(User.email == ADMIN_EMAIL))).scalars().one()
    self_demote = await client.patch(f"/api/v1/admin/users/{admin.id}", headers=admin_headers, json={"is_admin": False})
    assert self_demote.status_code == 400
    self_disable = await client.patch(f"/api/v1/admin/users/{admin.id}", headers=admin_headers, json={"is_active": False})
    assert self_disable.status_code == 400
    missing = await client.patch(f"/api/v1/admin/users/{uuid.uuid4()}", headers=admin_headers, json={"is_active": False})
    assert missing.status_code == 404

    audit = (await client.get("/api/v1/admin/audit-logs", headers=admin_headers)).json()
    entry = next(item for item in audit["items"] if item["target"] == email)
    assert entry["action"] == "user.update"
    assert entry["actor_email"] == ADMIN_EMAIL
    assert entry["details"] == {"is_active": [True, False]}


@pytest.mark.db
async def test_chatbot_moderation(client, admin_headers):
    owner_email = unique_email("bot_owner")
    owner = await register(client, owner_email)
    cb = (await client.post("/api/v1/chatbots", headers=owner, json={"name": "Moderated Bot"})).json()

    listing = (await client.get("/api/v1/admin/chatbots", params={"search": owner_email}, headers=admin_headers)).json()
    item = next(i for i in listing["items"] if i["id"] == cb["id"])
    assert item["owner_email"] == owner_email and item["documents"] == 0 and item["queries"] == 0

    patched = await client.patch(f"/api/v1/admin/chatbots/{cb['id']}", headers=admin_headers, json={"is_active": False})
    assert patched.status_code == 200 and patched.json()["is_active"] is False
    audit = (await client.get("/api/v1/admin/audit-logs", headers=admin_headers)).json()
    assert any(i["action"] == "chatbot.update" and i["target"] == cb["id"] for i in audit["items"])


@pytest.mark.db
async def test_settings_read_update_validate_and_audit(client, admin_headers, restore_platform_settings, db_session):
    current = (await client.get("/api/v1/admin/settings", headers=admin_headers)).json()
    assert current["llm_primary_model"]

    new_top_k = 7 if current["top_k"] != 7 else 6
    updated = await client.put("/api/v1/admin/settings", headers=admin_headers,
                               json={"top_k": new_top_k, "default_rag_mode": "agentic"})
    assert updated.status_code == 200
    assert updated.json()["top_k"] == new_top_k and updated.json()["default_rag_mode"] == "agentic"
    assert (await client.get("/api/v1/admin/settings", headers=admin_headers)).json()["top_k"] == new_top_k

    for bad in ({"top_k": 99}, {"toxicity_threshold": -1}, {"not_a_setting": True}, {"default_rag_mode": "x"},
                {"nim_model": "bad model!"}):
        assert (await client.put("/api/v1/admin/settings", headers=admin_headers, json=bad)).status_code == 422

    audit = (await db_session.execute(
        select(AuditLog).where(AuditLog.action == "settings.update").order_by(AuditLog.created_at.desc())
    )).scalars().first()
    assert audit.details["top_k"] == [current["top_k"], new_top_k]

    nim = await client.put("/api/v1/admin/settings", headers=admin_headers,
                           json={"nim_fallback_enabled": False, "nim_model": "qwen/qwen4-35b-a3b"})
    assert nim.status_code == 200 and nim.json()["nim_fallback_enabled"] is False


@pytest.mark.db
async def test_query_logs_filters(client, admin_headers, db_session, isolated_query_logs):
    chatbot = await _seed_bot_with_logs(db_session, [120.0, 240.0])
    all_logs = (await client.get("/api/v1/admin/query-logs", headers=admin_headers)).json()
    assert all_logs["total"] == 5
    blocked = (await client.get("/api/v1/admin/query-logs", params={"status": "blocked_input"},
                                headers=admin_headers)).json()
    assert blocked["total"] == 1
    assert blocked["items"][0]["guardrail_reason"] == "toxicity"
    assert blocked["items"][0]["chatbot_name"] == chatbot.name
    agentic = (await client.get("/api/v1/admin/query-logs", params={"mode": "agentic"}, headers=admin_headers)).json()
    assert agentic["total"] == 2
    paged = (await client.get("/api/v1/admin/query-logs", params={"page": 2, "page_size": 2},
                              headers=admin_headers)).json()
    assert len(paged["items"]) == 2 and paged["total"] == 5


@pytest.mark.db
async def test_system_status(client, admin_headers):
    data = (await client.get("/api/v1/admin/system", headers=admin_headers)).json()
    assert data["db"] == "ok"
    assert data["redis"] == "ok"
    assert data["llm"] == "unconfigured"  # no GROQ_API_KEY in tests
    assert data["nim"] == "unconfigured"
    assert data["worker"] in ("ok", "error", "unknown")
    assert data["environment"] == "testing"
