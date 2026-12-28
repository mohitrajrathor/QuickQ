"""Builds the real RAGAS metrics: judge LLM + local BGE embeddings.

Judge: NVIDIA NIM through langchain-openai (EVAL_JUDGE_PROVIDER=nim, default), a local Ollama model
(EVAL_JUDGE_PROVIDER=ollama, OpenAI-compatible endpoint) or Groq through
langchain-groq (EVAL_JUDGE_PROVIDER=groq). Imports of ragas / langchain happen inside functions so the
API process does not pay their import cost unless an evaluation actually runs.
"""
import os
import warnings

from langchain_core.embeddings import Embeddings

from app.core.config import settings
from app.services.eval.eval_config import EvalSettings

# Never send usage analytics from our eval runs to the ragas maintainers.
os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")


class JudgeNotConfiguredError(RuntimeError):
    """Raised when an evaluation is requested but the judge provider has no API key."""


class LocalBgeEmbeddings(Embeddings):
    """LangChain embeddings adapter over the already-loaded sentence-transformers model.

    Reuses the process-wide embedder (same BAAI/bge-small-en-v1.5 weights as retrieval) instead of
    loading a second copy. No query instruction prefix: answer relevancy compares question to
    question, so both sides must be embedded the same way.
    """

    def _encode(self, texts: list[str]) -> list[list[float]]:
        from app.services.ingestion.embedder import get_embedder

        model = get_embedder().model
        return model.encode(texts, convert_to_numpy=True, normalize_embeddings=True).tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode(texts) if texts else []

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text])[0]


def _rate_limiter(cfg: EvalSettings):
    from langchain_core.rate_limiters import InMemoryRateLimiter

    return InMemoryRateLimiter(requests_per_second=cfg.RPM / 60.0, check_every_n_seconds=0.2, max_bucket_size=1)


def _groq_judge(cfg: EvalSettings):
    if not settings.GROQ_API_KEY:
        raise JudgeNotConfiguredError("GROQ_API_KEY is not set; the Groq RAGAS judge needs a Groq key")
    from langchain_groq import ChatGroq

    return ChatGroq(
        model=cfg.JUDGE_MODEL,
        api_key=settings.GROQ_API_KEY,
        temperature=cfg.JUDGE_TEMPERATURE,
        max_tokens=cfg.JUDGE_MAX_TOKENS,
        timeout=cfg.JUDGE_TIMEOUT_SECONDS,
        max_retries=1,  # the engine does its own Retry-After aware retries
        rate_limiter=_rate_limiter(cfg),
    )


def _nim_judge(cfg: EvalSettings):
    if not settings.NIM_API_KEY:
        raise JudgeNotConfiguredError("NIM_API_KEY is not set; the NIM RAGAS judge needs an NVIDIA NIM key")
    from langchain_openai import ChatOpenAI

    # Thinking off: qwen reasoning tokens would eat JUDGE_MAX_TOKENS; ragas wants plain JSON.
    extra_body = {"chat_template_kwargs": {"enable_thinking": False}} if settings.NIM_DISABLE_THINKING else None
    return ChatOpenAI(
        model=cfg.NIM_JUDGE_MODEL,
        api_key=settings.NIM_API_KEY,
        base_url=settings.NIM_BASE_URL,
        temperature=cfg.JUDGE_TEMPERATURE,
        max_tokens=cfg.JUDGE_MAX_TOKENS,
        timeout=cfg.JUDGE_TIMEOUT_SECONDS,
        max_retries=1,
        rate_limiter=_rate_limiter(cfg),
        extra_body=extra_body,
    )


def _ollama_judge(cfg: EvalSettings):
    from langchain_openai import ChatOpenAI

    # reasoning_effort="none" turns off qwen3.5 thinking on Ollama's OpenAI endpoint, so ragas gets plain JSON.
    return ChatOpenAI(
        model=cfg.OLLAMA_JUDGE_MODEL,
        api_key="ollama",  # Ollama ignores the key but the client requires one
        base_url=cfg.OLLAMA_BASE_URL,
        temperature=cfg.JUDGE_TEMPERATURE,
        max_tokens=cfg.JUDGE_MAX_TOKENS,
        timeout=cfg.JUDGE_TIMEOUT_SECONDS,
        max_retries=1,
        rate_limiter=_rate_limiter(cfg),
        reasoning_effort="none",
    )


def build_judge_llm(cfg: EvalSettings):
    if cfg.JUDGE_PROVIDER == "nim":
        return _nim_judge(cfg)
    if cfg.JUDGE_PROVIDER == "ollama":
        return _ollama_judge(cfg)
    return _groq_judge(cfg)


def build_metrics(cfg: EvalSettings) -> dict:
    """Return {metric_name: ragas metric instance} for the four core RAGAS metrics."""
    with warnings.catch_warnings():
        # ragas 0.4 marks the LangChain wrappers as deprecated in favour of llm_factory;
        # they remain the supported path for LangChain chat models such as ChatGroq / ChatOpenAI.
        warnings.simplefilter("ignore", DeprecationWarning)
        from ragas.embeddings import LangchainEmbeddingsWrapper
        from ragas.llms import LangchainLLMWrapper
        from ragas.metrics import (
            Faithfulness,
            LLMContextPrecisionWithReference,
            LLMContextRecall,
            ResponseRelevancy,
        )

        # bypass_n: Groq (and some NIM models) reject n > 1, so ragas issues one request per generation.
        llm = LangchainLLMWrapper(build_judge_llm(cfg), bypass_n=True)
        embeddings = LangchainEmbeddingsWrapper(LocalBgeEmbeddings())
        return {
            "faithfulness": Faithfulness(llm=llm),
            "answer_relevancy": ResponseRelevancy(
                llm=llm, embeddings=embeddings, strictness=cfg.ANSWER_RELEVANCY_STRICTNESS
            ),
            "context_precision": LLMContextPrecisionWithReference(llm=llm),
            "context_recall": LLMContextRecall(llm=llm),
        }
