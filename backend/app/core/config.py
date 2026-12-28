from typing import Annotated

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_SECRET_KEY = "change_this_to_a_secure_random_key_in_production"


def _split_csv(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


class Settings(BaseSettings):
    # App
    PROJECT_NAME: str = Field(default="QuickQ")
    VERSION: str = Field(default="1.0.0", validation_alias=AliasChoices("APP_VERSION", "VERSION"))
    ENVIRONMENT: str = Field(default="development")  # development | testing | staging | production
    DEBUG: bool = Field(default=False)
    API_V1_STR: str = Field(default="/api/v1")
    DOCS_ENABLED: bool = Field(default=False)  # only relevant in production; docs are always on elsewhere
    FRONTEND_URL: str = Field(default="http://localhost:5173")

    # Logging & observability
    LOG_LEVEL: str = Field(default="INFO")
    LOG_JSON: bool = Field(default=True)
    METRICS_ENABLED: bool = Field(default=True)
    METRICS_TOKEN: str | None = Field(default=None)  # if set, GET /metrics requires "Authorization: Bearer <token>"
    OTEL_ENABLED: bool = Field(default=False)
    WARMUP_MODELS: bool = Field(default=True)  # preload embedder + guardrail model at startup

    # Security
    SECRET_KEY: str = Field(default=DEFAULT_SECRET_KEY)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7)
    ALGORITHM: str = Field(default="HS256")
    PASSWORD_MIN_LENGTH: int = Field(default=8)

    # Database
    DATABASE_URL: str = Field(default="postgresql+asyncpg://postgres:postgres@localhost:5555/chatbot_saas")
    DB_POOL_SIZE: int = Field(default=5)
    DB_MAX_OVERFLOW: int = Field(default=5)
    DB_ECHO: bool = Field(default=False)

    # Redis / Celery
    REDIS_URL: str = Field(default="redis://localhost:6379/0")
    TASKS_INLINE: bool = Field(default=False)  # run ingestion/eval in-process instead of Celery
    # When Celery publishing fails: run the task in-process (single-container deploys) or return 503.
    # Keep false on Cloud Run with CPU throttling, where post-response background work stalls.
    TASKS_INPROCESS_FALLBACK: bool = Field(default=True)

    # Rate limiting
    RATE_LIMIT_ENABLED: bool = Field(default=True)
    RATE_LIMIT_PER_MINUTE: int = Field(default=30)  # default for chat; admin can override at runtime
    AUTH_RATE_LIMIT_PER_MINUTE: int = Field(default=10)
    TRUSTED_PROXY_HOPS: int = Field(default=1)  # X-Forwarded-For entries added by trusted proxies
    # Daily budgets protecting the shared Groq quota (0 disables). Reset at 00:00 UTC.
    CHAT_DAILY_LIMIT_PER_IDENTITY: int = Field(default=40)  # chat messages per API key / user / IP
    EVAL_DAILY_QUESTIONS_PER_USER: int = Field(default=25)  # eval questions per non-admin user

    # Uploads
    MAX_UPLOAD_MB: int = Field(default=10)
    MAX_STORAGE_PER_USER_MB: int = Field(default=25)
    URL_FETCH_TIMEOUT_SECONDS: float = Field(default=10.0)
    URL_FETCH_MAX_MB: int = Field(default=5)

    # LLM: Groq primary + fallback; NVIDIA NIM is a slow last-resort tier (never first, never prompt guard)
    GROQ_API_KEY: str | None = Field(default=None)
    GROQ_PRIMARY_MODEL: str = Field(default="openai/gpt-oss-120b")
    GROQ_FALLBACK_MODEL: str = Field(default="openai/gpt-oss-20b")
    LLM_TIMEOUT_SECONDS: float = Field(default=20.0)
    NIM_API_KEY: str | None = Field(default=None, validation_alias=AliasChoices("NIM_API_KEY", "NVIDIA_NIM_KEY"))
    NIM_BASE_URL: str = Field(default="https://integrate.api.nvidia.com/v1")
    NIM_MODEL: str = Field(default="qwen/qwen4-35b-a3b")  # default for the admin-editable nim_model setting
    NIM_TIMEOUT_SECONDS: float = Field(default=60.0)  # NIM time-to-first-token can be 5-30s
    NIM_DISABLE_THINKING: bool = Field(default=True)  # qwen reasoning tokens otherwise eat max_tokens

    # Embedding & guardrails
    EMBEDDING_MODEL: str = Field(default="BAAI/bge-small-en-v1.5")
    GUARDRAILS_MODEL: str = Field(default="unitary/toxic-bert")
    GUARDRAILS_THRESHOLD: float = Field(default=0.7)

    # Retrieval / chunking defaults
    TOP_K: int = Field(default=5)
    CHUNK_SIZE: int = Field(default=512)
    CHUNK_OVERLAP: int = Field(default=50)

    # --- RAG settings (owned by rag agent) ---
    # LLM call policy
    LLM_MAX_RETRIES: int = Field(default=1)  # retries per model on 5xx/timeout (429 falls back immediately)
    LLM_BACKOFF_BASE_SECONDS: float = Field(default=0.4)
    LLM_CIRCUIT_FAILURE_THRESHOLD: int = Field(default=3)  # consecutive primary failures before routing to fallback
    LLM_CIRCUIT_COOLDOWN_SECONDS: float = Field(default=30.0)
    LLM_TEMPERATURE: float = Field(default=0.2)
    LLM_MAX_TOKENS: int = Field(default=1024)
    LLM_REASONING_EFFORT: str = Field(default="low")  # gpt-oss models: low | medium | high | "" to omit
    # Prompt-injection classifier (Groq-hosted Llama Prompt Guard 2), layered on top of the heuristics
    PROMPT_GUARD_ENABLED: bool = Field(default=True)
    PROMPT_GUARD_MODEL: str = Field(default="meta-llama/llama-prompt-guard-2-86m")
    PROMPT_GUARD_THRESHOLD: float = Field(default=0.8)
    PROMPT_GUARD_TIMEOUT_SECONDS: float = Field(default=2.0)
    # Retrieval
    EMBEDDING_QUERY_INSTRUCTION: str = Field(default="Represent this sentence for searching relevant passages: ")
    RAG_CANDIDATE_MULTIPLIER: int = Field(default=4)  # candidates per list = top_k * multiplier before fusion/rerank
    RRF_K: int = Field(default=60)
    RERANK_MODEL: str = Field(default="ms-marco-MiniLM-L-12-v2")
    RERANK_CACHE_DIR: str = Field(default="/tmp/flashrank")
    RERANK_MAX_CANDIDATES: int = Field(default=20)
    # Agentic mode
    AGENT_MAX_SEARCHES_PER_STEP: int = Field(default=3)
    AGENT_MAX_CONTEXT_CHUNKS: int = Field(default=8)
    AGENT_MAX_TOKENS_PER_STEP: int = Field(default=512)
    # --- end RAG settings ---

    # CORS (comma separated list in env)
    BACKEND_CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:5173", "http://localhost:3000"]
    )
    CORS_ORIGIN_REGEX: str | None = Field(default=None)  # e.g. ^https://quickq-.*\.vercel\.app$ for previews

    model_config = SettingsConfigDict(
        env_file=[".env", "../.env"],
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_origins(cls, value: object) -> object:
        parsed = _split_csv(value)
        if isinstance(parsed, list):
            return [origin.rstrip("/") for origin in parsed]
        return parsed

    @model_validator(mode="after")
    def _refuse_insecure_production(self) -> "Settings":
        if not self.is_production:
            return self
        if self.SECRET_KEY == DEFAULT_SECRET_KEY or len(self.SECRET_KEY) < 32:
            raise ValueError("Refusing to start: set a strong SECRET_KEY (>= 32 chars) in production")
        if self.DEBUG:
            raise ValueError("Refusing to start: DEBUG must be false in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @property
    def docs_enabled(self) -> bool:
        return not self.is_production or self.DOCS_ENABLED

    @property
    def cors_origins(self) -> list[str]:
        origins = list(self.BACKEND_CORS_ORIGINS)
        frontend = self.FRONTEND_URL.rstrip("/")
        if frontend and frontend not in origins:
            origins.append(frontend)
        return origins


settings = Settings()
