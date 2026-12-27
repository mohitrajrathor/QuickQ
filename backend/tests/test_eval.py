"""Eval API + Celery task flow (CSV upload -> RAG pipeline -> RAGAS scores), with LLM and judge mocked."""
import io

import pytest

from app.schemas.chat import ChatResponse, ChatSource
from app.services.eval.eval_cache import ScoreCache
from app.services.eval.eval_config import EvalSettings
from app.services.eval.eval_engine import METRIC_NAMES, RagasEvaluator
from app.services.eval.eval_parser import parse_and_validate_eval_csv

CSV = b"question,ground_truth\nWhat is QuickQ?,A RAG chatbot SaaS\nWhich LLM?,Groq Llama models\n"


def test_csv_parser_validation():
    items = parse_and_validate_eval_csv(CSV)
    assert [i["question"] for i in items] == ["What is QuickQ?", "Which LLM?"]

    aliased = parse_and_validate_eval_csv(b"Question,Reference\nQ1,A1\n,skipped\n")
    assert aliased == [{"question": "Q1", "ground_truth": "A1"}]

    with pytest.raises(Exception) as exc_info:
        parse_and_validate_eval_csv(b"question,invalid_column\nWhat is Python?,A language\n")
    assert "must contain 'question' and 'ground_truth'" in str(exc_info.value)


class _Metric:
    def __init__(self, value: float):
        self.value = value

    async def single_turn_ascore(self, sample, timeout=None):
        assert sample.retrieved_contexts == ["QuickQ is a multi-tenant RAG chatbot SaaS."]
        return self.value


def _fake_evaluator(tmp_path):
    cfg = EvalSettings(CACHE_DIR=str(tmp_path / "cache"), JUDGE_MODEL="judge-test-model")
    metrics = {name: _Metric(0.5 + 0.1 * i) for i, name in enumerate(METRIC_NAMES)}
    return RagasEvaluator(metrics=metrics, cache=ScoreCache(cfg.CACHE_DIR), config=cfg)


async def _fake_run_chat(db, chatbot, request, **kwargs):
    assert kwargs.get("record_usage") is False  # eval traffic must not count as user queries
    return ChatResponse(
        answer="QuickQ is a RAG chatbot SaaS [1].",
        sources=[ChatSource(content="QuickQ is a multi-tenant RAG chatbot SaaS.", source="01_product_overview.md")],
        mode=request.mode or "standard",
    )


@pytest.mark.db
async def test_eval_run_end_to_end(client, user_headers, monkeypatch, tmp_path):
    from app.core.config import settings
    from app.tasks import eval_task

    monkeypatch.setattr(settings, "TASKS_INLINE", True)
    monkeypatch.setattr(eval_task, "run_chat", _fake_run_chat)
    monkeypatch.setattr(eval_task, "RagasEvaluator", lambda: _fake_evaluator(tmp_path))

    cb = await client.post("/api/v1/chatbots", headers=user_headers, json={"name": "Eval Bot"})
    cb_id = cb.json()["id"]
    files = {"file": ("set.csv", io.BytesIO(CSV), "text/csv")}
    created = await client.post(f"/api/v1/chatbots/{cb_id}/eval", headers=user_headers, files=files,
                                data={"mode": "agentic"})
    assert created.status_code == 201, created.text
    run_id = created.json()["id"]

    runs = await client.get(f"/api/v1/chatbots/{cb_id}/eval", headers=user_headers)
    assert any(r["id"] == run_id for r in runs.json())

    detail = (await client.get(f"/api/v1/chatbots/{cb_id}/eval/{run_id}", headers=user_headers)).json()
    assert detail["status"] == "complete", detail
    assert detail["total_questions"] == 2
    assert detail["scored_questions"] == 2
    assert detail["average_faithfulness"] == 0.5
    assert detail["average_context_recall"] == 0.8
    assert all(r["generated_answer"].startswith("QuickQ is") for r in detail["results"])


@pytest.mark.db
async def test_eval_run_fails_cleanly_without_judge_key_then_resumes(client, user_headers, monkeypatch, tmp_path):
    from app.core.config import settings
    from app.tasks import eval_task

    monkeypatch.setattr(settings, "TASKS_INLINE", True)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    monkeypatch.setattr(eval_task, "run_chat", _fake_run_chat)

    cb = await client.post("/api/v1/chatbots", headers=user_headers, json={"name": "No Key Bot"})
    cb_id = cb.json()["id"]
    files = {"file": ("set.csv", io.BytesIO(CSV), "text/csv")}
    run_id = (await client.post(f"/api/v1/chatbots/{cb_id}/eval", headers=user_headers, files=files)).json()["id"]

    detail = (await client.get(f"/api/v1/chatbots/{cb_id}/eval/{run_id}", headers=user_headers)).json()
    assert detail["status"] == "failed"
    assert detail["scored_questions"] == 0

    # Once a judge is available the failed run resumes and completes.
    monkeypatch.setattr(eval_task, "RagasEvaluator", lambda: _fake_evaluator(tmp_path))
    resumed = await client.post(f"/api/v1/chatbots/{cb_id}/eval/{run_id}/resume", headers=user_headers)
    assert resumed.status_code == 200, resumed.text
    detail = (await client.get(f"/api/v1/chatbots/{cb_id}/eval/{run_id}", headers=user_headers)).json()
    assert detail["status"] == "complete"
    assert detail["scored_questions"] == 2
    again = await client.post(f"/api/v1/chatbots/{cb_id}/eval/{run_id}/resume", headers=user_headers)
    assert again.status_code == 409


@pytest.mark.db
async def test_eval_is_tenant_isolated(client, user_headers):
    from conftest import register, unique_email

    cb_id = (await client.post("/api/v1/chatbots", headers=user_headers, json={"name": "Mine"})).json()["id"]
    other = await register(client, unique_email("other"))
    files = {"file": ("set.csv", io.BytesIO(CSV), "text/csv")}
    response = await client.post(f"/api/v1/chatbots/{cb_id}/eval", headers=other, files=files)
    assert response.status_code == 404
    assert (await client.get(f"/api/v1/chatbots/{cb_id}/eval", headers=other)).status_code == 404


@pytest.mark.db
async def test_eval_rejects_too_many_questions(client, user_headers, monkeypatch):
    from app.services.eval import eval_config

    monkeypatch.setattr(eval_config.get_eval_settings(), "MAX_QUESTIONS", 1)
    cb_id = (await client.post("/api/v1/chatbots", headers=user_headers, json={"name": "Big"})).json()["id"]
    files = {"file": ("set.csv", io.BytesIO(CSV), "text/csv")}
    response = await client.post(f"/api/v1/chatbots/{cb_id}/eval", headers=user_headers, files=files)
    assert response.status_code == 400
    assert "limit is 1" in response.json()["detail"]
