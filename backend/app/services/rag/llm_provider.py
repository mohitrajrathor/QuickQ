"""LLM client: Groq primary -> Groq fallback -> NVIDIA NIM (slow last resort), with retries and a
circuit breaker on the primary model.

NIM is OpenAI-compatible and much slower (time-to-first-token 5-30s), so it is only ever tried after
every Groq model in the plan failed with a fall-back-worthy error, and never for the prompt guard.
"""
import asyncio
import logging
import random
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import groq
import openai
from groq import AsyncGroq
from openai import AsyncOpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)

GROQ, NIM = "groq", "nim"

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


def _is_recoverable(exc: Exception, provider: str) -> bool:
    """NIM is the last tier: any API/timeout failure there ends in LLMError instead of a raw SDK error."""
    if provider == NIM:
        return isinstance(exc, (openai.APIError, asyncio.TimeoutError))
    return _should_fall_back(exc)


class LLMError(Exception):
    """Raised when no model could produce a completion."""


class LLMUnconfiguredError(LLMError):
    """Raised when GROQ_API_KEY is missing."""


# Everything a caller of LLMClient should catch.
LLM_EXCEPTIONS = (LLMError, groq.APIError)


@dataclass
class LLMConfig:
    primary_model: str
    fallback_model: str
    fallback_enabled: bool = True
    nim_enabled: bool = True  # last-resort NIM tier; also requires fallback_enabled and NIM_API_KEY
    nim_model: str = field(default_factory=lambda: settings.NIM_MODEL)


@dataclass
class LLMResult:
    content: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    model: str | None = None
    provider: str | None = None  # "groq" | "nim"
    fallback_used: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0


# One planned attempt: (model, provider, is_fallback).
Attempt = tuple[str, str, bool]


def default_llm_config() -> LLMConfig:
    return LLMConfig(
        primary_model=settings.GROQ_PRIMARY_MODEL,
        fallback_model=settings.GROQ_FALLBACK_MODEL,
        fallback_enabled=True,
    )


def is_llm_configured() -> bool:
    """Groq is required: NIM is too slow to serve as the only provider."""
    return bool(settings.GROQ_API_KEY)


def is_nim_configured() -> bool:
    return bool(settings.NIM_API_KEY)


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


class LLMClient:
    def __init__(self, client: AsyncGroq | None = None, breaker: CircuitBreaker | None = None,
                 nim_client: AsyncOpenAI | None = None):
        self._client = client
        self._nim_client = nim_client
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

    @property
    def nim_client(self) -> AsyncOpenAI:
        if self._nim_client is None:
            self._nim_client = AsyncOpenAI(
                api_key=settings.NIM_API_KEY,
                base_url=settings.NIM_BASE_URL,
                timeout=settings.NIM_TIMEOUT_SECONDS,
                max_retries=0,
            )
        return self._nim_client

    def _nim_available(self, config: LLMConfig) -> bool:
        if not (config.fallback_enabled and config.nim_enabled and config.nim_model):
            return False
        return self._nim_client is not None or is_nim_configured()

    def _model_plan(self, config: LLMConfig) -> list[Attempt]:
        """Ordered attempts honoring the circuit breaker: Groq primary, Groq fallback, then NIM."""
        has_fallback = config.fallback_enabled and config.fallback_model and config.fallback_model != config.primary_model
        plan: list[Attempt] = []
        if not (has_fallback and self.breaker.is_open(config.primary_model)):
            plan.append((config.primary_model, GROQ, False))
        if has_fallback:
            plan.append((config.fallback_model, GROQ, True))
        if self._nim_available(config):
            plan.append((config.nim_model, NIM, True))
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

    async def _create_nim(self, model: str, messages: list[dict], **kwargs):
        """Single attempt (no retries: it is the slow last tier) with its own, longer timeout."""
        if settings.NIM_DISABLE_THINKING:
            kwargs.setdefault("extra_body", {"chat_template_kwargs": {"enable_thinking": False}})
        if kwargs.get("stream"):
            kwargs.setdefault("stream_options", {"include_usage": True})
        return await asyncio.wait_for(
            self.nim_client.chat.completions.create(model=model, messages=messages, **kwargs),
            timeout=settings.NIM_TIMEOUT_SECONDS + 5,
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

    async def _call(self, attempt: Attempt, messages: list[dict], **kwargs):
        model, provider, _ = attempt
        if provider == NIM:
            logger.warning("Both Groq models failed; using the slow NIM fallback (%s)", model)
            return await self._create_nim(model, messages, **kwargs)
        return await self._create_with_retries(model, messages, **kwargs)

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
        for attempt in self._model_plan(config):
            model, provider, is_fallback = attempt
            try:
                response = await self._call(attempt, messages, **kwargs)
            except Exception as exc:
                if not _is_recoverable(exc, provider):
                    raise
                logger.warning("LLM model %s (%s) failed (%s); trying the next model", model, provider,
                               type(exc).__name__)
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
                provider=provider,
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
        """Yield tokens; fills `result` (model, provider, fallback_used, usage, content) as it goes.

        Falls back to the next model only when the failure happens before the first token.
        """
        config = config or default_llm_config()
        kwargs.setdefault("temperature", settings.LLM_TEMPERATURE)
        kwargs.setdefault("max_tokens", settings.LLM_MAX_TOKENS)
        last_error: Exception | None = None
        for attempt in self._model_plan(config):
            model, provider, is_fallback = attempt
            emitted = False
            try:
                response = await self._call(attempt, messages, stream=True, **kwargs)
                async for chunk in response:
                    prompt_tokens, completion_tokens = _read_usage(chunk)
                    if prompt_tokens or completion_tokens:
                        result.prompt_tokens, result.completion_tokens = prompt_tokens, completion_tokens
                    token = chunk.choices[0].delta.content if chunk.choices else None
                    if not token:
                        continue
                    if not emitted:
                        result.model, result.provider, result.fallback_used = model, provider, is_fallback
                        emitted = True
                    result.content += token
                    yield token
            except Exception as exc:
                if not _is_recoverable(exc, provider):
                    raise
                self._record(model, config, success=False)
                if emitted:
                    raise LLMError("LLM stream interrupted") from exc
                last_error = exc
                continue
            self._record(model, config, success=True)
            if not emitted:
                result.model, result.provider, result.fallback_used = model, provider, is_fallback
            return
        raise LLMError(f"All LLM models failed: {type(last_error).__name__}") from last_error


_llm_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client
