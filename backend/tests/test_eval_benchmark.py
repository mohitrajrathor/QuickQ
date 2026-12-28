"""eval/run_benchmark.py + eval/load_test.py + seed/test-set data: offline checks (httpx MockTransport)."""
import json
import sys
from pathlib import Path

import httpx
import pytest

EVAL_DIR = Path(__file__).resolve().parents[2] / "eval"
sys.path.insert(0, str(EVAL_DIR))

import bench_common  # noqa: E402
import load_test  # noqa: E402
import run_benchmark  # noqa: E402


@pytest.fixture
def no_sleep(monkeypatch):
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(run_benchmark.asyncio, "sleep", fake_sleep)
    return waits


def test_testset_is_well_formed_and_grounded_in_kb():
    questions = bench_common.load_testset(bench_common.DEFAULT_TESTSET)
    kb = {p.name for p in (EVAL_DIR / "datasets" / "quickq_kb").glob("*.md")}
    types = {q["type"] for q in questions}
    assert types == {"single_hop", "multi_hop", "unanswerable"}
    assert len(questions) >= 30
    assert len({q["id"] for q in questions}) == len(questions)
    for q in questions:
        assert q["ground_truth"]
        assert set(q["source_docs"]) <= kb, q["id"]
        if q["type"] == "multi_hop":
            assert len(q["source_docs"]) >= 2, q["id"]
        if q["type"] == "unanswerable":
            assert q["source_docs"] == []


@pytest.mark.parametrize("answer,expected", [
    ("I couldn't find information about that in the knowledge base.", True),
    ("I couldn\u2019t find that in the docs.", True),
    ("The documentation does not mention Slack.", True),
    ("Access tokens expire after 30 minutes [1].", False),
    ("", False),
])
def test_refusal_detection(answer, expected):
    assert bench_common.is_refusal(answer) is expected


def test_percentile_interpolates():
    assert bench_common.percentile(list(range(1, 11)), 50) == 5.5
    assert bench_common.percentile(list(range(1, 11)), 95) == 9.6
    assert bench_common.percentile([], 95) is None


async def test_pacer_spaces_requests(monkeypatch):
    clock = {"now": 100.0}
    waits: list[float] = []
    monkeypatch.setattr(bench_common.time, "monotonic", lambda: clock["now"])

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(bench_common.asyncio, "sleep", fake_sleep)
    pacer = bench_common.Pacer(per_minute=30)
    for _ in range(3):
        await pacer.wait()
    assert waits == [2.0, 4.0]


async def test_ask_retries_429_with_retry_after(no_sleep):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        assert request.url.path == "/api/v1/chat/web/bot-1"
        assert json.loads(request.content)["mode"] == "agentic"
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return httpx.Response(200, json={
            "answer": "Use agentic mode [1].", "sources": [{"content": "ctx", "source": "06.md"}],
            "mode": "agentic", "model": "openai/gpt-oss-120b", "fallback_used": False,
            "latency_ms": 900.0, "steps": [{"type": "plan", "detail": "x"}], "blocked": False,
        })

    target = bench_common.ChatTarget(api_url="http://test", chatbot_id="bot-1")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await run_benchmark.ask(client, target, "q", "agentic", bench_common.Pacer(0))
    assert result["ok"] and result["rate_limited"] == 1
    assert result["contexts"] == ["ctx"] and result["steps"] == 1
    assert no_sleep == [3.0]


async def test_ask_stops_on_daily_limit_instead_of_sleeping_until_midnight(no_sleep):
    def handler(request):
        return httpx.Response(429, headers={"retry-after": "40000"}, json={"detail": "Daily chat limit reached"})

    target = bench_common.ChatTarget(api_url="http://t", chatbot_id="b")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await run_benchmark.ask(client, target, "q", "standard", bench_common.Pacer(0))
    assert result["ok"] is False and result["status_code"] == 429 and "daily limit" in result["error"]
    assert no_sleep == []


def test_api_key_target_uses_header_and_endpoint():
    target = bench_common.ChatTarget(api_url="https://api.x/", chatbot_id="b", api_key="sk_live")
    assert target.url == "https://api.x/api/v1/chat/b"
    assert target.request_headers()["X-API-Key"] == "sk_live"


def _record(qid, qtype, answer, wall, scores=None):
    record = {"id": qid, "type": qtype, "question": "q", "ground_truth": "g", "ok": True, "answer": answer,
              "wall_ms": wall, "server_ms": wall - 50, "contexts": ["c"], "fallback_used": False, "steps": 0,
              "rate_limited": 0}
    if scores:
        record["scores"] = scores
    return record


def _report():
    good = {"faithfulness": 1.0, "answer_relevancy": 0.8, "context_precision": 0.9, "context_recall": 1.0}
    half = {"faithfulness": 0.5, "answer_relevancy": 0.6, "context_precision": 0.7, "context_recall": 0.5}
    records = [
        _record("q1", "single_hop", "A [1].", 1000, good),
        _record("q2", "multi_hop", "B [1][2].", 2000, half),
        _record("q3", "unanswerable", "I couldn't find information about that in the knowledge base.", 500),
        _record("q4", "unanswerable", "Yes, it has Slack.", 700),
        {"id": "q5", "type": "single_hop", "question": "q", "ok": False, "error": "HTTP 500", "rate_limited": 0},
    ]
    meta = {"measured_at": "2026-12-27T10:00:00Z", "n_questions": 5, "question_types": {}, "api_host": "localhost",
            "chatbot_id": "bot", "judge_model": "openai/gpt-oss-120b", "ragas_version": "0.4.4"}
    return run_benchmark.build_report({"standard": records}, meta)


def test_summary_metrics():
    s = _report()["variants"]["standard"]
    assert s["faithfulness"] == 0.75
    assert s["context_recall"] == 0.75
    assert s["refusal_accuracy_on_unanswerable"] == 0.5
    assert s["false_refusal_rate_on_answerable"] == 0.0
    assert s["n_errors"] == 1 and s["n_scored"] == 2
    assert s["p50_ms"] == 850.0
    assert s["single_hop"]["faithfulness"] == 1.0 and s["multi_hop"]["n"] == 1


def test_summary_splits_quality_and_latency_by_serving_tier():
    good = {"faithfulness": 1.0, "answer_relevancy": 0.8, "context_precision": 0.9, "context_recall": 1.0}
    half = {"faithfulness": 0.5, "answer_relevancy": 0.6, "context_precision": 0.7, "context_recall": 0.5}
    primary = _record("q1", "single_hop", "A [1].", 1000, good) | {"model": "openai/gpt-oss-120b", "provider": "groq"}
    small = _record("q2", "single_hop", "B [1].", 1500, half) | {"model": "openai/gpt-oss-20b", "provider": "groq",
                                                                   "fallback_used": True}
    nim = _record("q3", "multi_hop", "C [1].", 9000, half) | {"model": "qwen/qwen4-35b-a3b", "provider": "nim",
                                                                "fallback_used": True}
    meta = {"measured_at": "2026-12-28T10:00:00Z", "n_questions": 3, "question_types": {}, "api_host": "h",
            "chatbot_id": "bot", "judge_model": "qwen/qwen4-35b-a3b", "judge_provider": "nim",
            "primary_model": "openai/gpt-oss-120b"}
    report = run_benchmark.build_report({"standard": [primary, small, nim]}, meta)
    s = report["variants"]["standard"]
    assert s["provider_mix"] == {"primary": 1, "groq_fallback": 1, "nim": 1}
    assert s["primary_only"]["faithfulness"] == 1.0 and s["primary_only"]["n"] == 1
    assert s["tiers"]["nim"]["p50_ms"] == 9000.0 and s["tiers"]["nim"]["models"] == ["qwen/qwen4-35b-a3b"]
    assert s["faithfulness"] == round((1.0 + 0.5 + 0.5) / 3, 4)  # overall still covers every tier
    markdown = run_benchmark.render_markdown(report)
    assert "(nim)" in markdown and "| standard | nim | qwen/qwen4-35b-a3b | 1 |" in markdown
    assert run_benchmark.frontend_metrics(report)["judge_provider"] == "nim"


def test_outputs_written_for_frontend(tmp_path):
    report = _report()
    run_dir = run_benchmark.write_outputs(report, tmp_path, publish=True)
    assert (run_dir / "results.json").exists()
    assert "| standard |" in (run_dir / "summary.md").read_text()
    metrics = json.loads((tmp_path / "metrics.json").read_text())
    assert metrics["judge_model"] == "openai/gpt-oss-120b"
    assert metrics["n_questions"] == 5
    mode = metrics["modes"]["standard"]
    for key in ("faithfulness", "answer_relevancy", "context_precision", "context_recall",
                "p50_ms", "p95_ms", "refusal_accuracy_on_unanswerable"):
        assert key in mode
    assert json.loads((tmp_path / "latest.json").read_text())["variants"]["standard"]["n_ok"] == 4


async def test_benchmark_dry_run_makes_no_requests(capsys):
    await run_benchmark.run(run_benchmark.parse_args(["--dry-run", "--limit", "3"]))
    assert "3 questions" in capsys.readouterr().out


def test_settings_variant_requires_admin():
    with pytest.raises(SystemExit):
        run_benchmark._validate(run_benchmark.parse_args(["--chatbot-id", "x"]), ["standard_dense"])


def test_load_test_summary_separates_429_from_errors():
    args = load_test.parse_args(["--target", "guardrail", "--chatbot-id", "x"])
    results = [{"status": 200, "ms": 10.0, "blocked": True}] * 6 + [{"status": 429, "ms": 2.0}] * 3 + \
              [{"status": 500, "ms": 5.0}, {"status": None, "ms": 1.0, "error": "ConnectError"}]
    report = load_test.summarize(args, results, elapsed=2.0)
    assert report["rate_limited_429"] == 3
    assert report["error_rate"] == round(2 / 11, 4)
    assert report["guardrail_block_rate"] == 1.0
    assert report["throughput_rps"] == 5.5
    assert report["error_rate_excluding_429"] == report["error_rate"]
    assert report["non_2xx_rate"] == round(5 / 11, 4)  # 429s included


async def test_benchmark_aborts_when_primary_call_budget_is_exceeded(capsys):
    args = run_benchmark.parse_args(["--dry-run", "--limit", "4", "--max-primary-calls", "10"])
    with pytest.raises(SystemExit, match="exceeds --max-primary-calls"):
        await run_benchmark.run(args)  # 4 standard + 4 x 5 agentic = 24 > 10
    assert "Estimated primary-model calls: ~24" in capsys.readouterr().out


def test_load_test_chat_target_requires_opt_in():
    with pytest.raises(SystemExit):
        load_test._validate(load_test.parse_args(["--target", "chat", "--chatbot-id", "x"]))


def test_seed_dry_run_lists_kb(capsys):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts import seed_demo

    seed_demo.main(["--dry-run"])
    out = capsys.readouterr().out
    assert "QuickQ Assistant" in out
    assert out.count("[dry-run] document:") == len(list((EVAL_DIR / "datasets" / "quickq_kb").glob("*.md")))


def test_retrieval_scoring():
    import retrieval_eval

    scored = retrieval_eval.score_ranking(["b.md", "a.md", "a.md", "c.md"], ["a.md", "z.md"])
    assert scored == {"hit": 1.0, "doc_recall": 0.5, "rr": 0.5}
    assert retrieval_eval.score_ranking(["x.md"], ["a.md"]) == {"hit": 0.0, "doc_recall": 0.0, "rr": 0.0}
    rows = [{"type": "single_hop", "ms": 10.0, "hit": 1.0, "doc_recall": 1.0, "rr": 1.0},
            {"type": "multi_hop", "ms": 20.0, "hit": 1.0, "doc_recall": 0.5, "rr": 0.5}]
    summary = retrieval_eval.summarize(rows)
    assert summary["mrr"] == 0.75 and summary["multi_hop"]["doc_recall_at_k"] == 0.5
