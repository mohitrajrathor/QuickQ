"""Real RAGAS scoring for question / answer / contexts / reference samples.

Metrics: faithfulness, answer_relevancy (ragas ResponseRelevancy), context_precision
(LLMContextPrecisionWithReference) and context_recall (LLMContextRecall), judged by an NVIDIA NIM
(default) or Groq model (EVAL_JUDGE_PROVIDER).

Built for free tiers: requests are throttled (EVAL_RPM), 429s are retried honoring
Retry-After, a very long Retry-After (daily quota) aborts with JudgeQuotaExhaustedError, and
every metric score is cached on disk so a re-run resumes where the last one stopped.
"""
import asyncio
import logging
import math
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from importlib import metadata
from typing import Any

from app.services.eval.eval_cache import ScoreCache, cache_key
from app.services.eval.eval_config import EvalSettings, get_eval_settings

logger = logging.getLogger(__name__)

METRIC_NAMES = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")
REFERENCE_METRICS = frozenset({"context_precision", "context_recall"})
_TRY_AGAIN_PATTERN = re.compile(r"try again in\s+(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:([\d.]+)s)?", re.IGNORECASE)


class JudgeQuotaExhaustedError(RuntimeError):
    """The judge provider asked us to wait longer than EVAL_MAX_RETRY_WAIT_SECONDS (e.g. daily cap)."""

    def __init__(self, retry_after: float, detail: str = ""):
        super().__init__(f"Judge quota exhausted; provider asked to retry after {retry_after:.0f}s. {detail}")
        self.retry_after = retry_after


@dataclass
class EvalSample:
    question: str
    answer: str
    contexts: list[str]
    ground_truth: str | None = None


@dataclass
class SampleScore:
    scores: dict[str, float | None] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def ragas_version() -> str:
    try:
        return metadata.version("ragas")
    except metadata.PackageNotFoundError:
        return "unknown"


def _status_code(exc: BaseException) -> int | None:
    code = getattr(exc, "status_code", None)
    if code is None:
        code = getattr(getattr(exc, "response", None), "status_code", None)
    return code if isinstance(code, int) else None


def is_rate_limit_error(exc: BaseException) -> bool:
    if _status_code(exc) == 429:
        return True
    text = str(exc).lower()
    return "rate limit" in text or "rate_limit" in text or "429" in text


def retry_after_seconds(exc: BaseException) -> float | None:
    """Read Retry-After from the HTTP response, else parse Groq's 'try again in 1m2.5s' message."""
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    raw = headers.get("retry-after") if hasattr(headers, "get") else None
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    match = _TRY_AGAIN_PATTERN.search(str(exc))
    if not match or not any(match.groups()):
        return None
    hours, minutes, seconds = (float(g) if g else 0.0 for g in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def _clean_score(value: Any) -> float | None:
    if value is None:
        return None
    score = float(getattr(value, "value", value))
    return None if math.isnan(score) else round(score, 4)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (ValueError, TypeError, KeyError)) and not is_rate_limit_error(exc):
        return False  # bad sample / programming error: retrying cannot help
    return True


def aggregate(scores: list[SampleScore]) -> dict[str, float | None]:
    """Mean of each metric over the samples where it was computed (None-safe)."""
    result: dict[str, float | None] = {}
    for name in METRIC_NAMES:
        values = [s.scores[name] for s in scores if s.scores.get(name) is not None]
        result[name] = round(sum(values) / len(values), 4) if values else None
    return result


class RagasEvaluator:
    """Scores samples with real ragas metrics. Pass `metrics` to inject fakes in tests."""

    def __init__(self, metrics: dict[str, Any] | None = None, cache: ScoreCache | None = None,
                 config: EvalSettings | None = None):
        self.config = config or get_eval_settings()
        self.judge_provider = self.config.JUDGE_PROVIDER
        self.judge_model = self.config.judge_model
        self.cache = cache if cache is not None else ScoreCache(self.config.CACHE_DIR)
        self._metrics = metrics
        self._rate_limit_streak = 0  # metrics in a row that failed on rate limits after all retries
        wanted = {m.strip() for m in self.config.METRICS.split(",") if m.strip()}
        unknown = wanted - set(METRIC_NAMES)
        if unknown:
            raise ValueError(f"Unknown EVAL_METRICS {sorted(unknown)}; choose from {METRIC_NAMES}")
        self.metric_names = tuple(m for m in METRIC_NAMES if m in wanted)

    @property
    def metrics(self) -> dict[str, Any]:
        if self._metrics is None:
            from app.services.eval.judge import build_metrics

            self._metrics = build_metrics(self.config)
        return self._metrics

    def _key(self, name: str, sample: EvalSample) -> str:
        payload = {"q": sample.question, "a": sample.answer, "c": sample.contexts}
        if name in REFERENCE_METRICS:
            payload["gt"] = sample.ground_truth
        if name == "answer_relevancy":
            payload["strictness"] = self.config.ANSWER_RELEVANCY_STRICTNESS
        return cache_key(name, self.judge_model, payload)

    async def _with_retries(self, call: Callable[[], Awaitable[Any]]) -> Any:
        cfg = self.config
        for attempt in range(cfg.MAX_RETRIES + 1):
            try:
                result = await call()
                self._rate_limit_streak = 0
                return result
            except JudgeQuotaExhaustedError:
                raise
            except Exception as exc:  # judge/provider errors come from several SDKs
                if attempt >= cfg.MAX_RETRIES or not _is_retryable(exc):
                    self._note_final_failure(exc)
                    raise
                wait = retry_after_seconds(exc) if is_rate_limit_error(exc) else None
                if wait is not None and wait > cfg.MAX_RETRY_WAIT_SECONDS:
                    raise JudgeQuotaExhaustedError(wait, type(exc).__name__) from exc
                wait = wait if wait is not None else cfg.BACKOFF_BASE_SECONDS * (2 ** attempt)
                logger.warning("Judge call failed (%s), retry %d in %.1fs", type(exc).__name__, attempt + 1, wait)
                await asyncio.sleep(wait)
        raise RuntimeError("unreachable")

    def _note_final_failure(self, exc: BaseException) -> None:
        """Stop the run when bare 429s keep exhausting every retry (quota spent, no Retry-After given)."""
        if not is_rate_limit_error(exc):
            self._rate_limit_streak = 0
            return
        self._rate_limit_streak += 1
        if self._rate_limit_streak >= self.config.MAX_CONSECUTIVE_RATE_LIMIT_FAILURES:
            raise JudgeQuotaExhaustedError(
                0, f"{self._rate_limit_streak} metrics in a row rate-limited after all retries"
            ) from exc

    def _skip_value(self, name: str, sample: EvalSample) -> tuple[bool, float | None, str | None]:
        """Decide metrics that cannot / need not call the judge. Returns (skip, value, reason)."""
        if name in REFERENCE_METRICS and not sample.ground_truth:
            return True, None, "no reference answer"
        if not sample.contexts:
            if name in REFERENCE_METRICS:
                return True, 0.0, None  # nothing retrieved: no precision, no recall
            if name == "faithfulness":
                return True, None, "no retrieved contexts"
        if not sample.answer.strip():
            return True, None, "empty answer"
        return False, None, None

    async def _score_metric(self, name: str, sample: EvalSample) -> float | None:
        from ragas import SingleTurnSample

        key = self._key(name, sample)
        cached = self.cache.get(key)
        if cached is not None:
            return cached.get("score")
        ragas_sample = SingleTurnSample(
            user_input=sample.question,
            response=sample.answer,
            retrieved_contexts=sample.contexts,
            reference=sample.ground_truth,
        )
        metric = self.metrics[name]
        raw = await self._with_retries(
            lambda: metric.single_turn_ascore(ragas_sample, timeout=self.config.JUDGE_TIMEOUT_SECONDS * 4)
        )
        score = _clean_score(raw)
        self.cache.set(key, {"score": score, "metric": name, "judge_model": self.judge_model})
        return score

    async def score_sample(self, sample: EvalSample) -> SampleScore:
        result = SampleScore()
        for name in self.metric_names:
            skip, value, reason = self._skip_value(name, sample)
            if skip:
                result.scores[name] = value
                if reason:
                    result.errors[name] = reason
                continue
            try:
                result.scores[name] = await self._score_metric(name, sample)
            except JudgeQuotaExhaustedError:
                raise
            except Exception as exc:
                logger.warning("Metric %s failed: %s", name, type(exc).__name__)
                result.scores[name] = None
                result.errors[name] = f"{type(exc).__name__}: {str(exc)[:200]}"
        return result

    async def score_many(self, samples: list[EvalSample],
                         on_result: Callable[[int, SampleScore], Awaitable[None] | None] | None = None
                         ) -> list[SampleScore]:
        """Score samples with at most EVAL_MAX_WORKERS in flight; on_result(index, score) fires per sample.

        If the judge quota runs out, samples not yet started are skipped and JudgeQuotaExhaustedError
        is raised after in-flight samples finish (their scores are already cached / reported).
        """
        semaphore = asyncio.Semaphore(self.config.MAX_WORKERS)
        results: list[SampleScore | None] = [None] * len(samples)
        stop = asyncio.Event()

        async def _one(index: int, sample: EvalSample) -> None:
            async with semaphore:
                if stop.is_set():
                    return
                try:
                    results[index] = await self.score_sample(sample)
                except JudgeQuotaExhaustedError:
                    stop.set()
                    raise
            if on_result is not None:
                maybe = on_result(index, results[index])
                if asyncio.iscoroutine(maybe):
                    await maybe

        outcomes = await asyncio.gather(*(_one(i, s) for i, s in enumerate(samples)), return_exceptions=True)
        for outcome in outcomes:
            if isinstance(outcome, BaseException):
                raise outcome
        return [r for r in results if r is not None]
