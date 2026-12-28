"""RAGAS eval engine: retries, quota handling, caching and real ragas metrics with a scripted LLM.

No network: the judge LLM is either a fake metric or LangChain's FakeListChatModel.
"""
import json
import math
import warnings

import groq
import httpx
import pytest

from app.services.eval import eval_engine
from app.services.eval.eval_cache import ScoreCache
from app.services.eval.eval_config import EvalSettings
from app.services.eval.eval_engine import (
    METRIC_NAMES,
    EvalSample,
    JudgeQuotaExhaustedError,
    RagasEvaluator,
    SampleScore,
    aggregate,
    retry_after_seconds,
)

_REQUEST = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


def rate_limit_error(retry_after: str | None = None, message: str = "Rate limit reached") -> groq.RateLimitError:
    headers = {"retry-after": retry_after} if retry_after else {}
    response = httpx.Response(429, request=_REQUEST, headers=headers)
    return groq.RateLimitError(message, response=response, body=None)


class FakeMetric:
    """Mimics a ragas metric: returns scripted values / raises scripted errors, counts calls."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes) or [0.9]
        self.calls = 0

    async def single_turn_ascore(self, sample, timeout=None):
        outcome = self.outcomes[min(self.calls, len(self.outcomes) - 1)]
        self.calls += 1
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def config(tmp_path, **overrides) -> EvalSettings:
    values = {"CACHE_DIR": str(tmp_path / "cache"), "BACKOFF_BASE_SECONDS": 0.0, "MAX_RETRIES": 3,
              "MAX_RETRY_WAIT_SECONDS": 90.0, "MAX_WORKERS": 2}
    return EvalSettings(**{**values, **overrides})


def evaluator(tmp_path, metrics: dict, **overrides) -> RagasEvaluator:
    cfg = config(tmp_path, **overrides)
    return RagasEvaluator(metrics=metrics, cache=ScoreCache(cfg.CACHE_DIR), config=cfg)


def all_metrics(value=0.8) -> dict:
    return {name: FakeMetric(value) for name in METRIC_NAMES}


SAMPLE = EvalSample(
    question="How long is an access token valid?",
    answer="Access tokens expire after 30 minutes [1].",
    contexts=["Access tokens expire after 30 minutes; refresh tokens are valid for 7 days."],
    ground_truth="Access tokens expire after 30 minutes.",
)


@pytest.fixture
def no_sleep(monkeypatch):
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(eval_engine.asyncio, "sleep", fake_sleep)
    return waits


async def test_scores_all_four_metrics(tmp_path):
    result = await evaluator(tmp_path, all_metrics(0.75)).score_sample(SAMPLE)
    assert result.scores == {name: 0.75 for name in METRIC_NAMES}
    assert result.errors == {}


async def test_nan_scores_become_none(tmp_path):
    metrics = all_metrics()
    metrics["faithfulness"] = FakeMetric(float("nan"))
    result = await evaluator(tmp_path, metrics).score_sample(SAMPLE)
    assert result.scores["faithfulness"] is None


async def test_cache_makes_reruns_free(tmp_path):
    metrics = all_metrics(0.6)
    await evaluator(tmp_path, metrics).score_sample(SAMPLE)
    second = await evaluator(tmp_path, metrics).score_sample(SAMPLE)
    assert second.scores["context_recall"] == 0.6
    assert all(metric.calls == 1 for metric in metrics.values())


async def test_cache_key_changes_with_answer(tmp_path):
    metrics = all_metrics(0.6)
    await evaluator(tmp_path, metrics).score_sample(SAMPLE)
    changed = EvalSample(SAMPLE.question, "Tokens last a day.", SAMPLE.contexts, SAMPLE.ground_truth)
    await evaluator(tmp_path, metrics).score_sample(changed)
    assert metrics["faithfulness"].calls == 2


async def test_rate_limit_retry_honors_retry_after(tmp_path, no_sleep):
    metrics = all_metrics()
    metrics["faithfulness"] = FakeMetric(rate_limit_error("7"), 0.9)
    result = await evaluator(tmp_path, metrics).score_sample(SAMPLE)
    assert result.scores["faithfulness"] == 0.9
    assert no_sleep == [7.0]


async def test_transient_errors_use_exponential_backoff(tmp_path, no_sleep):
    metrics = all_metrics()
    metrics["answer_relevancy"] = FakeMetric(TimeoutError(), TimeoutError(), 0.5)
    result = await evaluator(tmp_path, metrics, BACKOFF_BASE_SECONDS=1.0).score_sample(SAMPLE)
    assert result.scores["answer_relevancy"] == 0.5
    assert no_sleep == [1.0, 2.0]


async def test_persistent_failure_is_recorded_not_raised(tmp_path, no_sleep):
    metrics = all_metrics()
    metrics["context_precision"] = FakeMetric(RuntimeError("judge returned garbage"))
    result = await evaluator(tmp_path, metrics, MAX_RETRIES=1).score_sample(SAMPLE)
    assert result.scores["context_precision"] is None
    assert "RuntimeError" in result.errors["context_precision"]
    assert result.scores["faithfulness"] == 0.8


async def test_daily_quota_aborts_with_quota_error(tmp_path, no_sleep):
    metrics = all_metrics()
    metrics["faithfulness"] = FakeMetric(rate_limit_error(message="Please try again in 7m12.5s"))
    with pytest.raises(JudgeQuotaExhaustedError) as info:
        await evaluator(tmp_path, metrics).score_sample(SAMPLE)
    assert math.isclose(info.value.retry_after, 432.5)
    assert no_sleep == []


async def test_score_many_stops_after_quota_and_keeps_cached_progress(tmp_path, no_sleep):
    metrics = all_metrics()
    quota = rate_limit_error("3600")
    metrics["context_recall"] = FakeMetric(0.7, quota)
    samples = [SAMPLE, EvalSample("Q2", "A2", ["ctx"], "GT2"), EvalSample("Q3", "A3", ["ctx"], "GT3")]
    seen: list[int] = []
    with pytest.raises(JudgeQuotaExhaustedError):
        await evaluator(tmp_path, metrics, MAX_WORKERS=1).score_many(samples, on_result=lambda i, s: seen.append(i))
    assert seen == [0]
    # Resume: first sample comes from cache, quota is back.
    metrics["context_recall"] = FakeMetric(0.4)
    results = await evaluator(tmp_path, metrics, MAX_WORKERS=1).score_many(samples)
    assert [r.scores["context_recall"] for r in results] == [0.7, 0.4, 0.4]


async def test_bare_429s_on_every_retry_stop_the_run_instead_of_spinning(tmp_path, no_sleep):
    """NIM-style spent quota: 429 with no Retry-After forever. Must stop after N metrics, not crawl through all."""
    metrics = {name: FakeMetric(rate_limit_error()) for name in all_metrics()}
    samples = [SAMPLE, EvalSample("Q2", "A2", ["ctx"], "GT2"), EvalSample("Q3", "A3", ["ctx"], "GT3")]
    ev = evaluator(tmp_path, metrics, MAX_WORKERS=1, MAX_RETRIES=2, MAX_CONSECUTIVE_RATE_LIMIT_FAILURES=3)
    with pytest.raises(JudgeQuotaExhaustedError):
        await ev.score_many(samples)
    calls = sum(m.calls for m in metrics.values())
    assert calls == 3 * (2 + 1)  # 3 metrics x (1 try + 2 retries), then stop; later samples never start


async def test_rate_limit_streak_resets_after_a_success(tmp_path, no_sleep):
    metrics = all_metrics()
    metrics["faithfulness"] = FakeMetric(rate_limit_error())
    metrics["answer_relevancy"] = FakeMetric(rate_limit_error())
    ev = evaluator(tmp_path, metrics, MAX_RETRIES=0, MAX_CONSECUTIVE_RATE_LIMIT_FAILURES=3)
    result = await ev.score_sample(SAMPLE)  # 2 rate-limited metrics, then successes reset the streak
    assert result.scores["faithfulness"] is None and result.scores["context_recall"] is not None


async def test_skip_rules_without_contexts_or_reference(tmp_path):
    metrics = all_metrics()
    no_context = await evaluator(tmp_path, metrics).score_sample(EvalSample("Q", "A", [], "GT"))
    assert no_context.scores["faithfulness"] is None
    assert no_context.scores["context_precision"] == 0.0
    assert no_context.scores["context_recall"] == 0.0
    no_reference = await evaluator(tmp_path, metrics).score_sample(EvalSample("Q", "A", ["ctx"], None))
    assert no_reference.scores["context_recall"] is None
    assert no_reference.errors["context_recall"] == "no reference answer"


def test_retry_after_parsing():
    assert retry_after_seconds(rate_limit_error("12")) == 12.0
    assert retry_after_seconds(rate_limit_error(message="try again in 1h2m3s")) == 3723.0
    assert retry_after_seconds(rate_limit_error(message="try again in 2.5s")) == 2.5
    assert retry_after_seconds(RuntimeError("boom")) is None


def test_aggregate_ignores_missing_scores():
    scores = [
        SampleScore(scores={"faithfulness": 1.0, "answer_relevancy": None}),
        SampleScore(scores={"faithfulness": 0.5, "answer_relevancy": 0.8}),
    ]
    summary = aggregate(scores)
    assert summary["faithfulness"] == 0.75
    assert summary["answer_relevancy"] == 0.8
    assert summary["context_recall"] is None


@pytest.mark.parametrize("provider,key", [("groq", "GROQ_API_KEY"), ("nim", "NIM_API_KEY")])
def test_build_metrics_requires_the_judge_providers_key(monkeypatch, tmp_path, provider, key):
    from app.core.config import settings
    from app.services.eval.judge import JudgeNotConfiguredError, build_metrics

    monkeypatch.setattr(settings, key, "")
    with pytest.raises(JudgeNotConfiguredError):
        build_metrics(config(tmp_path, JUDGE_PROVIDER=provider))


def test_judge_defaults_to_nim_and_resolves_model_per_provider(tmp_path):
    assert config(tmp_path).JUDGE_PROVIDER == "nim"
    assert config(tmp_path).judge_model == "qwen/qwen4-35b-a3b"
    groq_cfg = config(tmp_path, JUDGE_PROVIDER="groq", JUDGE_MODEL="qwen/qwen3.8-27b")
    assert groq_cfg.judge_model == "qwen/qwen3.8-27b"
    ev = RagasEvaluator(metrics={}, cache=ScoreCache(None), config=groq_cfg)
    assert (ev.judge_provider, ev.judge_model) == ("groq", "qwen/qwen3.8-27b")


def test_build_metrics_with_nim_judge_uses_chat_openai_on_nim(monkeypatch, tmp_path):
    from langchain_openai import ChatOpenAI

    from app.core.config import settings
    from app.services.eval.judge import build_metrics

    monkeypatch.setattr(settings, "NIM_API_KEY", "nvapi-test-not-a-real-key")
    metrics = build_metrics(config(tmp_path, JUDGE_PROVIDER="nim", RPM=30))
    judge = metrics["faithfulness"].llm.langchain_llm
    assert isinstance(judge, ChatOpenAI)
    assert judge.model_name == "qwen/qwen4-35b-a3b"
    assert str(judge.openai_api_base).rstrip("/") == settings.NIM_BASE_URL.rstrip("/")
    assert judge.extra_body == {"chat_template_kwargs": {"enable_thinking": False}}
    assert judge.rate_limiter is not None and metrics["faithfulness"].llm.bypass_n is True


def test_build_metrics_with_ollama_judge_targets_local_openai_endpoint(tmp_path):
    from langchain_openai import ChatOpenAI

    from app.services.eval.judge import build_metrics

    cfg = config(tmp_path, JUDGE_PROVIDER="ollama", OLLAMA_JUDGE_MODEL="qwen3.5:4b")
    assert cfg.judge_model == "qwen3.5:4b"
    judge = build_metrics(cfg)["faithfulness"].llm.langchain_llm
    assert isinstance(judge, ChatOpenAI)
    assert judge.model_name == "qwen3.5:4b"
    assert str(judge.openai_api_base).rstrip("/") == "http://localhost:11434/v1"
    assert judge.reasoning_effort == "none"


def test_build_metrics_uses_real_ragas_classes_and_groq_judge(monkeypatch, tmp_path):
    from langchain_groq import ChatGroq
    from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall, ResponseRelevancy

    from app.core.config import settings
    from app.services.eval.judge import build_metrics

    monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test_not_a_real_key")
    metrics = build_metrics(config(tmp_path, JUDGE_PROVIDER="groq", JUDGE_MODEL="openai/gpt-oss-120b",
                                   ANSWER_RELEVANCY_STRICTNESS=1))
    assert isinstance(metrics["faithfulness"], Faithfulness)
    assert isinstance(metrics["answer_relevancy"], ResponseRelevancy)
    assert isinstance(metrics["context_precision"], LLMContextPrecisionWithReference)
    assert isinstance(metrics["context_recall"], LLMContextRecall)
    judge = metrics["faithfulness"].llm.langchain_llm
    assert isinstance(judge, ChatGroq)
    assert judge.model_name == "openai/gpt-oss-120b"
    assert judge.rate_limiter is not None
    assert metrics["faithfulness"].llm.bypass_n is True
    assert metrics["answer_relevancy"].strictness == 1


def _scripted_llm(responses: list[dict]):
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from ragas.llms import LangchainLLMWrapper

        return LangchainLLMWrapper(FakeListChatModel(responses=[json.dumps(r) for r in responses]))


async def test_real_ragas_faithfulness_with_scripted_judge(tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from ragas.metrics import Faithfulness

    llm = _scripted_llm([
        {"statements": ["Access tokens expire after 30 minutes.", "Refresh tokens last a year."]},
        {"statements": [
            {"statement": "Access tokens expire after 30 minutes.", "reason": "stated", "verdict": 1},
            {"statement": "Refresh tokens last a year.", "reason": "context says 7 days", "verdict": 0},
        ]},
    ])
    ev = evaluator(tmp_path, {**all_metrics(), "faithfulness": Faithfulness(llm=llm)})
    result = await ev.score_sample(SAMPLE)
    assert result.scores["faithfulness"] == 0.5


async def test_real_ragas_context_recall_with_scripted_judge(tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from ragas.metrics import LLMContextRecall

    llm = _scripted_llm([
        {"classifications": [
            {"statement": "Access tokens expire after 30 minutes.", "reason": "in context", "attributed": 1},
        ]},
    ])
    ev = evaluator(tmp_path, {**all_metrics(), "context_recall": LLMContextRecall(llm=llm)})
    result = await ev.score_sample(SAMPLE)
    assert result.scores["context_recall"] == 1.0


def test_local_bge_embeddings_adapter_uses_shared_model(monkeypatch):
    import numpy as np

    from app.services.eval import judge

    class FakeModel:
        def encode(self, texts, **kwargs):
            assert kwargs["normalize_embeddings"] is True
            return np.ones((len(texts), 3))

    class FakeEmbedder:
        model = FakeModel()

    monkeypatch.setattr("app.services.ingestion.embedder.get_embedder", lambda: FakeEmbedder())
    adapter = judge.LocalBgeEmbeddings()
    assert adapter.embed_query("hi") == [1.0, 1.0, 1.0]
    assert len(adapter.embed_documents(["a", "b"])) == 2
    assert adapter.embed_documents([]) == []


async def test_real_ragas_answer_relevancy_and_precision_with_scripted_judge(tmp_path, monkeypatch):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        from ragas.embeddings import LangchainEmbeddingsWrapper
        from ragas.metrics import LLMContextPrecisionWithReference, ResponseRelevancy

    from app.services.eval import judge

    class FakeEmbedder:
        class model:  # noqa: N801 - mimics SentenceTransformer attribute access
            @staticmethod
            def encode(texts, **kwargs):
                import numpy as np

                return np.array([[1.0, 0.0] for _ in texts])

    monkeypatch.setattr("app.services.ingestion.embedder.get_embedder", lambda: FakeEmbedder())
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        embeddings = LangchainEmbeddingsWrapper(judge.LocalBgeEmbeddings())
    relevancy = ResponseRelevancy(
        llm=_scripted_llm([{"question": "How long is an access token valid?", "noncommittal": 0}]),
        embeddings=embeddings, strictness=1,
    )
    precision = LLMContextPrecisionWithReference(
        llm=_scripted_llm([{"reason": "states the 30 minute expiry", "verdict": 1}])
    )
    ev = evaluator(tmp_path, {**all_metrics(), "answer_relevancy": relevancy, "context_precision": precision})
    result = await ev.score_sample(SAMPLE)
    assert result.scores["answer_relevancy"] == 1.0  # identical embeddings, committal answer
    assert result.scores["context_precision"] == 1.0
