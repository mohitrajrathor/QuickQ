"""Settings for the RAGAS judge. Read from env vars prefixed with EVAL_ (e.g. EVAL_JUDGE_PROVIDER).

Kept separate from app.core.config so the eval stack can be tuned without touching the API config.
Default judge: NVIDIA NIM (latency does not matter for judging, and it keeps the small Groq daily quota
for chat). The throttle defaults stay under both the NIM free tier (~40 RPM) and Groq (~30 RPM per model).
"""
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EvalSettings(BaseSettings):
    JUDGE_PROVIDER: Literal["nim", "groq", "ollama"] = Field(default="nim")
    JUDGE_MODEL: str = Field(default="qwen/qwen3.8-27b")  # Groq judge model (JUDGE_PROVIDER=groq)
    NIM_JUDGE_MODEL: str = Field(default="qwen/qwen4-35b-a3b")  # NIM judge model (JUDGE_PROVIDER=nim)
    # Local judge via Ollama's OpenAI-compatible API (JUDGE_PROVIDER=ollama): no quota, no network cost.
    OLLAMA_BASE_URL: str = Field(default="http://localhost:11434/v1")
    OLLAMA_JUDGE_MODEL: str = Field(default="qwen3.5:9b-q4_K_M")
    JUDGE_TEMPERATURE: float = Field(default=0.0)
    JUDGE_MAX_TOKENS: int = Field(default=2048)
    JUDGE_TIMEOUT_SECONDS: float = Field(default=60.0)
    RPM: int = Field(default=25, ge=1)  # judge requests per minute (client-side throttle)
    MAX_WORKERS: int = Field(default=2, ge=1)  # samples scored concurrently
    MAX_RETRIES: int = Field(default=5, ge=0)  # retries per metric on 429 / transient errors
    MAX_RETRY_WAIT_SECONDS: float = Field(default=90.0)  # longer Retry-After = quota exhausted, stop the run
    # Providers like NIM answer a spent quota with bare 429s (no Retry-After). After this many metrics in a row
    # fail on rate limits even after all retries, treat the quota as exhausted and stop instead of spinning.
    MAX_CONSECUTIVE_RATE_LIMIT_FAILURES: int = Field(default=3, ge=1)
    BACKOFF_BASE_SECONDS: float = Field(default=4.0)
    ANSWER_RELEVANCY_STRICTNESS: int = Field(default=1, ge=1, le=5)  # generated questions per answer
    CACHE_DIR: str = Field(default=".eval_cache")
    # Comma list of metrics to compute (subset of faithfulness, answer_relevancy, context_precision,
    # context_recall). Lets a quota-limited run skip the costliest metric and resume it later from cache.
    METRICS: str = Field(default="faithfulness,answer_relevancy,context_precision,context_recall")
    MAX_QUESTIONS: int = Field(default=100, ge=1)  # per eval run uploaded through the API

    @property
    def judge_model(self) -> str:
        if self.JUDGE_PROVIDER == "nim":
            return self.NIM_JUDGE_MODEL
        if self.JUDGE_PROVIDER == "ollama":
            return self.OLLAMA_JUDGE_MODEL
        return self.JUDGE_MODEL

    model_config = SettingsConfigDict(
        env_prefix="EVAL_",
        env_file=[".env", "../.env"],
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_eval_settings() -> EvalSettings:
    return EvalSettings()
