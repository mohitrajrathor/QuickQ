"""Groq LLM client with primary/fallback models, retries and a circuit breaker."""
import asyncio
import logging
import random
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import groq
from groq import AsyncGroq

from app.core.config import settings

logger = logging.getLogger(__name__)

# Errors worth retrying / falling back on. APITimeoutError subclasses APIConnectionError.
_TRANSIENT_ERRORS = (
    groq.RateLimitError,
    groq.InternalServerError,
    groq.APIConnectionError,
    asyncio.TimeoutError,
)
# Model-specific failures: retrying the same model is pointless, but the fallback model may work
# (413 = request over the model's tokens-per-minute limit, 404 / 400 model_* = model unavailable).
_MODEL_UNAVAILABLE_CODES = {"model_not_found", "model_decommissioned", "model_not_active"}


def _is_model_specific(exc: Exception) -> bool:
    if not isinstance(exc, groq.APIStatusError):
        return False
    if exc.status_code in (404, 413):
        return True
    body = exc.body if isinstance(exc.body, dict) else {}
    error = body.get("error", body)
    code = error.get("code") if isinstance(error, dict) else None
    return exc.status_code == 400 and code in _MODEL_UNAVAILABLE_CODES


def _should_fall_back(exc: Exception) -> bool:
    return isinstance(exc, _TRANSIENT_ERRORS) or _is_model_specific(exc)


class LLMError(Exception):
    """Raised when no model could produce a completion."""


class LLMUnconfiguredError(LLMError):
    """Raised when GROQ_API_KEY is missing."""


# Everything a caller of GroqClient should catch.
LLM_EXCEPTIONS = (LLMError, groq.APIError)


@dataclass
class LLMConfig:
    primary_model: str
    fallback_model: str
    fallback_enabled: bool = True


@dataclass
class LLMResult:
    content: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    model: str | None = None
    fallback_used: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0


def default_llm_config() -> LLMConfig:
    return LLMConfig(
        primary_model=settings.GROQ_PRIMARY_MODEL,
        fallback_model=settings.GROQ_FALLBACK_MODEL,
        fallback_enabled=True,
    )


def is_llm_configured() -> bool:
    return bool(settings.GROQ_API_KEY)


class CircuitBreaker:
    """Opens after N consecutive failures of a model; stays open for a cooldown."""

    def __init__(self, failure_threshold: int, cooldown_seconds: float):
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._failures: dict[str, int] = {}
        self._opened_at: dict[str, float] = {}

    def is_open(self, model: str) -> bool:
        opened_at = self._opened_at.get(model)
        if opened_at is None:
            return False
        if time.monotonic() - opened_at >= self.cooldown_seconds:
            # Half-open: let the next request probe the primary model again.
            self._opened_at.pop(model, None)
            self._failures[model] = self.failure_threshold - 1
            return False
        return True

    def record_success(self, model: str) -> None:
        self._failures.pop(model, None)
        self._opened_at.pop(model, None)

    def record_failure(self, model: str) -> None:
        count = self._failures.get(model, 0) + 1
        self._failures[model] = count
        if count >= self.failure_threshold and model not in self._opened_at:
            self._opened_at[model] = time.monotonic()
            logger.warning("LLM circuit opened for model %s after %d failures", model, count)


def _backoff_seconds(attempt: int) -> float:
    base = settings.LLM_BACKOFF_BASE_SECONDS * (2 ** attempt)
    return base + random.uniform(0, base)


def _parse_tool_calls(message) -> list[dict]:
    calls = []
    for call in getattr(message, "tool_calls", None) or []:
        calls.append({
            "id": call.id,
            "name": call.function.name,
            "arguments": call.function.arguments or "{}",
        })
    return calls


def _read_usage(obj) -> tuple[int, int]:
    usage = getattr(obj, "usage", None)
    if usage is None:
        x_groq = getattr(obj, "x_groq", None)
        usage = getattr(x_groq, "usage", None) if x_groq is not None else None
    if usage is None:
        return 0, 0
    return int(getattr(usage, "prompt_tokens", 0) or 0), int(getattr(usage, "completion_tokens", 0) or 0)


class GroqClient:
    def __init__(self, client: AsyncGroq | None = None, breaker: CircuitBreaker | None = None):
        self._client = client
        self.breaker = breaker or CircuitBreaker(
            settings.LLM_CIRCUIT_FAILURE_THRESHOLD, settings.LLM_CIRCUIT_COOLDOWN_SECONDS
        )

    @property
    def client(self) -> AsyncGroq:
        if self._client is None:
            if not settings.GROQ_API_KEY:
                raise LLMUnconfiguredError("GROQ_API_KEY is not configured")
            # SDK retries disabled: retry/fallback policy lives in this class.
            self._client = AsyncGroq(
                api_key=settings.GROQ_API_KEY,
                timeout=settings.LLM_TIMEOUT_SECONDS,
                max_retries=0,
            )
        return self._client

    def _model_plan(self, config: LLMConfig) -> list[tuple[str, bool]]:
        """Ordered (model, is_fallback) attempts honoring the circuit breaker."""
        has_fallback = config.fallback_enabled and config.fallback_model and config.fallback_model != config.primary_model
        if has_fallback and self.breaker.is_open(config.primary_model):
            return [(config.fallback_model, True)]
        plan = [(config.primary_model, False)]
        if has_fallback:
            plan.append((config.fallback_model, True))
        return plan

    def _record(self, model: str, config: LLMConfig, success: bool) -> None:
        if model != config.primary_model:
            return
        if success:
            self.breaker.record_success(model)
        else:
            self.breaker.record_failure(model)

    async def _create(self, model: str, messages: list[dict], **kwargs):
        if model.startswith("openai/gpt-oss") and settings.LLM_REASONING_EFFORT:
            # Reasoning tokens count toward max_tokens; keep them small so answers aren't truncated.
            kwargs.setdefault("reasoning_effort", settings.LLM_REASONING_EFFORT)
        return await asyncio.wait_for(
            self.client.chat.completions.create(model=model, messages=messages, **kwargs),
            timeout=settings.LLM_TIMEOUT_SECONDS + 5,
        )

    async def _create_with_retries(self, model: str, messages: list[dict], **kwargs):
        last_error: Exception | None = None
        for attempt in range(settings.LLM_MAX_RETRIES + 1):
            try:
                return await self._create(model, messages, **kwargs)
            except groq.RateLimitError:
                # Groq limits are per model: switching to the fallback beats waiting.
                raise
            except _TRANSIENT_ERRORS as exc:
                last_error = exc
                logger.warning("LLM call failed (model=%s attempt=%d): %s", model, attempt + 1, type(exc).__name__)
                if attempt < settings.LLM_MAX_RETRIES:
                    await asyncio.sleep(_backoff_seconds(attempt))
        raise last_error  # type: ignore[misc]

    async def complete(
        self,
        messages: list[dict],
        config: LLMConfig | None = None,
        **kwargs,
    ) -> LLMResult:
        """Non-streaming completion. kwargs pass through (tools, tool_choice, response_format...)."""
        config = config or default_llm_config()
        kwargs.setdefault("temperature", settings.LLM_TEMPERATURE)
        kwargs.setdefault("max_tokens", settings.LLM_MAX_TOKENS)
        last_error: Exception | None = None
        for model, is_fallback in self._model_plan(config):
            try:
                response = await self._create_with_retries(model, messages, **kwargs)
            except Exception as exc:
                if not _should_fall_back(exc):
                    raise
                logger.warning("LLM model %s failed (%s); trying the next model", model, type(exc).__name__)
                self._record(model, config, success=False)
                last_error = exc
                continue
            self._record(model, config, success=True)
            message = response.choices[0].message
            prompt_tokens, completion_tokens = _read_usage(response)
            return LLMResult(
                content=message.content or "",
                tool_calls=_parse_tool_calls(message),
                model=model,
                fallback_used=is_fallback,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
        raise LLMError(f"All LLM models failed: {type(last_error).__name__}") from last_error

    async def stream(
        self,
        messages: list[dict],
        result: LLMResult,
        config: LLMConfig | None = None,
        **kwargs,
    ) -> AsyncIterator[str]:
        """Yield tokens; fills `result` (model, fallback_used, usage, content) as it goes.

        Falls back to the next model only when the failure happens before the first token.
        """
        config = config or default_llm_config()
        kwargs.setdefault("temperature", settings.LLM_TEMPERATURE)
        kwargs.setdefault("max_tokens", settings.LLM_MAX_TOKENS)
        last_error: Exception | None = None
        for model, is_fallback in self._model_plan(config):
            emitted = False
            try:
                response = await self._create_with_retries(model, messages, stream=True, **kwargs)
                async for chunk in response:
                    prompt_tokens, completion_tokens = _read_usage(chunk)
                    if prompt_tokens or completion_tokens:
                        result.prompt_tokens, result.completion_tokens = prompt_tokens, completion_tokens
                    token = chunk.choices[0].delta.content if chunk.choices else None
                    if not token:
                        continue
                    if not emitted:
                        result.model, result.fallback_used, emitted = model, is_fallback, True
                    result.content += token
                    yield token
            except Exception as exc:
                if not _should_fall_back(exc):
                    raise
                self._record(model, config, success=False)
                if emitted:
                    raise LLMError("LLM stream interrupted") from exc
                last_error = exc
                continue
            self._record(model, config, success=True)
            if not emitted:
                result.model, result.fallback_used = model, is_fallback
            return
        raise LLMError(f"All LLM models failed: {type(last_error).__name__}") from last_error


_llm_client: GroqClient | None = None


def get_llm_client() -> GroqClient:
    global _llm_client
    if _llm_client is None:
        _llm_client = GroqClient()
    return _llm_client
