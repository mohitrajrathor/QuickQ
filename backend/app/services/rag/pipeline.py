"""Chat pipeline shared by the JSON and SSE endpoints (and the eval worker).

`chat_events` is the single implementation: it yields (event, data) tuples
("step", "sources", "token", "done", "error"). `run_chat` collects them into a ChatResponse.
"""
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field

import anyio
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chatbot import Chatbot
from app.schemas.chat import ChatRequest, ChatResponse, ChatSource, ChatStep
from app.services.guardrails.guard import GuardConfig, GuardResult, check_input, check_output, check_output_leak
from app.services.platform_settings import get_platform_settings
from app.services.rag import telemetry
from app.services.rag.agent import AgentState, run_agent
from app.services.rag.citations import normalize_citations, split_pending_citation
from app.services.rag.llm_provider import (
    LLM_EXCEPTIONS,
    LLMConfig,
    LLMResult,
    LLMUnconfiguredError,
    get_llm_client,
    is_llm_configured,
)
from app.services.rag.prompt_builder import (
    NO_ANSWER_MESSAGE,
    build_condense_messages,
    build_system_prompt,
    build_user_prompt,
    new_canary,
)
from app.services.rag.retriever import RetrievalOptions, retrieve

logger = logging.getLogger(__name__)

UNAVAILABLE_MESSAGE = "The assistant is temporarily unavailable. Please try again in a moment."
UNCONFIGURED_MESSAGE = "The language model is not configured on this server."
_FINISH_TIMEOUT_SECONDS = 5.0
_SEGMENT_END = re.compile(r"[.!?\n][\"')\]]*\s*$")


@dataclass
class RunState:
    """Everything needed for the done event, usage log and metrics."""
    mode: str
    started: float = field(default_factory=time.perf_counter)
    status: str = "ok"
    model: str | None = None
    provider: str | None = None  # "nim" when any LLM call of the request was served by NIM
    fallback_used: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0
    retrieved_chunks: int = 0
    guardrail_reason: str | None = None
    guardrail_stage: str | None = None
    error: str | None = None
    message: str | None = None

    @property
    def latency_ms(self) -> float:
        return round((time.perf_counter() - self.started) * 1000, 1)

    def add_llm(self, result: LLMResult) -> None:
        self.prompt_tokens += result.prompt_tokens
        self.completion_tokens += result.completion_tokens
        self.model = result.model or self.model
        self.add_provider(result.provider)
        self.fallback_used = self.fallback_used or result.fallback_used

    def add_provider(self, provider: str | None) -> None:
        if provider and self.provider != "nim":
            self.provider = provider

    def block(self, stage: str, verdict: GuardResult) -> None:
        self.status = f"blocked_{stage}"
        self.guardrail_stage = stage
        self.guardrail_reason = verdict.reason
        self.message = verdict.message

    def done_payload(self) -> dict:
        payload = {
            "mode": self.mode,
            "model": self.model,
            "provider": self.provider,
            "fallback_used": self.fallback_used,
            "latency_ms": self.latency_ms,
            "blocked": self.status.startswith("blocked"),
        }
        if self.message and payload["blocked"]:
            payload["message"] = self.message
        return payload


@dataclass
class RunConfig:
    mode: str
    llm: LLMConfig
    guard: GuardConfig
    retrieval: RetrievalOptions
    agentic_max_steps: int


def _resolve_config(platform, requested_mode: str | None) -> RunConfig:
    mode = requested_mode or platform.default_rag_mode
    if mode == "agentic" and not platform.agentic_enabled:
        mode = "standard"
    return RunConfig(
        mode=mode,
        llm=LLMConfig(platform.llm_primary_model, platform.llm_fallback_model, platform.fallback_enabled,
                      platform.nim_fallback_enabled, platform.nim_model),
        guard=GuardConfig(platform.guardrails_enabled, platform.toxicity_threshold, platform.prompt_injection_enabled),
        retrieval=RetrievalOptions(platform.top_k, platform.hybrid_search_enabled, platform.rerank_enabled),
        agentic_max_steps=platform.agentic_max_steps,
    )


def to_source(chunk: dict) -> dict:
    return ChatSource(
        id=chunk.get("id"),
        content=chunk.get("content", ""),
        source=chunk.get("source") or "Document",
        page=chunk.get("page"),
        score=chunk.get("score"),
    ).model_dump()


async def _condense(request: ChatRequest, config: RunConfig, state: RunState) -> str:
    """Rewrite a follow-up into a standalone question with the small/fast model."""
    if not request.history:
        return request.message
    history = [turn.model_dump() for turn in request.history]
    # Groq only: condensing is optional, so it is never worth a slow NIM call.
    small = LLMConfig(config.llm.fallback_model or config.llm.primary_model, config.llm.primary_model,
                      config.llm.fallback_enabled, nim_enabled=False)
    try:
        result = await get_llm_client().complete(
            build_condense_messages(history, request.message), small, temperature=0.0, max_tokens=200,
        )
    except LLM_EXCEPTIONS as exc:
        logger.warning("Follow-up condensation failed, using raw message: %s", type(exc).__name__)
        return request.message
    state.prompt_tokens += result.prompt_tokens
    state.completion_tokens += result.completion_tokens
    return result.content.strip().strip('"') or request.message


async def _gather_context(db: AsyncSession, chatbot: Chatbot, question: str, config: RunConfig,
                          state: RunState) -> AsyncIterator[tuple[str, object]]:
    """Yields step events, ending with ("context", chunks)."""
    if config.mode == "standard":
        chunks = await retrieve(db, question, chatbot.id, options=config.retrieval)
        method = "hybrid" if config.retrieval.hybrid else "vector"
        reranked = " + rerank" if config.retrieval.rerank else ""
        yield "step", {"type": "search", "detail": f"Retrieved {len(chunks)} passages ({method}{reranked})"}
        yield "context", chunks
        return
    agent_state = AgentState()
    async for step in run_agent(db, chatbot.id, question, llm_config=config.llm, options=config.retrieval,
                                max_steps=config.agentic_max_steps, state=agent_state):
        yield "step", step
    state.prompt_tokens += agent_state.prompt_tokens
    state.completion_tokens += agent_state.completion_tokens
    state.fallback_used = state.fallback_used or agent_state.fallback_used
    state.model = agent_state.model or state.model
    state.add_provider(agent_state.provider)
    yield "context", agent_state.chunks


async def _check_segment(full_text: str, segment: str, system_prompt: str, canary: str,
                         config: RunConfig) -> GuardResult:
    leak = check_output_leak(full_text, system_prompt, canary, config.guard)
    if leak.blocked:
        return leak
    return await check_output(segment, system_prompt, canary, config.guard)


def _segment_ready(buffer: str) -> bool:
    return len(buffer) >= 300 or (len(buffer) >= 40 and bool(_SEGMENT_END.search(buffer)))


async def _generate(chatbot: Chatbot, question: str, chunks: list[dict], config: RunConfig,
                    state: RunState) -> AsyncIterator[tuple[str, object]]:
    """Stream the cited answer. With guardrails on, text is released one sentence at a time
    after the output checks pass, so blocked content never reaches the client."""
    canary = new_canary()
    system_prompt = build_system_prompt(chatbot.instructions, canary)
    messages = [{"role": "system", "content": system_prompt},
                {"role": "user", "content": build_user_prompt(chunks, question)}]
    result = LLMResult()
    verdict = GuardResult()
    buffer = ""
    async with aclosing(get_llm_client().stream(messages, result, config.llm)) as tokens:
        async for token in tokens:
            buffer += token
            if config.guard.enabled and not _segment_ready(buffer):
                continue
            ready, pending = split_pending_citation(buffer)
            if not ready:
                continue
            verdict = await _check_segment(result.content, ready, system_prompt, canary, config)
            if verdict.blocked:
                break
            yield "token", {"t": normalize_citations(ready)}
            buffer = pending
    if buffer and not verdict.blocked:
        verdict = await _check_segment(result.content, buffer, system_prompt, canary, config)
        if not verdict.blocked:
            yield "token", {"t": normalize_citations(buffer)}
    state.add_llm(result)
    if verdict.blocked:
        state.block("output", verdict)


async def chat_events(db: AsyncSession, chatbot: Chatbot, request: ChatRequest, *, channel: str,
                      user_id: uuid.UUID | None, record_usage: bool = True) -> AsyncIterator[tuple[str, object]]:
    platform = await get_platform_settings(db)
    config = _resolve_config(platform, request.mode)
    state = RunState(mode=config.mode)
    try:
        async for event in _run(db, chatbot, request, config, state):
            yield event
    except LLM_EXCEPTIONS as exc:
        state.status, state.error = "error", type(exc).__name__
        message = UNCONFIGURED_MESSAGE if isinstance(exc, LLMUnconfiguredError) else UNAVAILABLE_MESSAGE
        logger.warning("Chat LLM failure for chatbot %s: %s", chatbot.id, type(exc).__name__)
        yield "error", {"message": message}
    except Exception as exc:
        state.status, state.error = "error", type(exc).__name__
        logger.exception("Chat pipeline failed for chatbot %s", chatbot.id)
        yield "error", {"message": "Something went wrong while answering. Please try again."}
    else:
        yield "done", state.done_payload()
    finally:
        if record_usage:
            # Shielded: when an SSE client disconnects, Starlette cancels this generator's task and
            # an unshielded await here would be cancelled before the query log row is written.
            with anyio.CancelScope(shield=True), anyio.move_on_after(_FINISH_TIMEOUT_SECONDS):
                await _finish(db, chatbot, channel, user_id, state)


async def _run(db: AsyncSession, chatbot: Chatbot, request: ChatRequest, config: RunConfig,
               state: RunState) -> AsyncIterator[tuple[str, object]]:
    history = [turn.content for turn in request.history]
    verdict = await check_input(request.message, config.guard, history)
    if verdict.blocked:
        state.block("input", verdict)
        yield "token", {"t": verdict.message}
        return
    if not is_llm_configured():
        raise LLMUnconfiguredError("GROQ_API_KEY is not configured")

    question = await _condense(request, config, state)
    chunks: list[dict] = []
    async for event, data in _gather_context(db, chatbot, question, config, state):
        if event == "context":
            chunks = data
            continue
        yield event, data
    state.retrieved_chunks = len(chunks)
    yield "sources", [to_source(chunk) for chunk in chunks]

    if not chunks:
        yield "step", {"type": "answer", "detail": "No relevant passages found"}
        yield "token", {"t": NO_ANSWER_MESSAGE}
        return
    yield "step", {"type": "answer", "detail": f"Writing answer from {len(chunks)} sources"}
    async for event in _generate(chatbot, question, chunks, config, state):
        yield event


async def _finish(db: AsyncSession, chatbot: Chatbot, channel: str, user_id: uuid.UUID | None,
                  state: RunState) -> None:
    telemetry.observe_query(state.mode, state.status, state.latency_ms, state.fallback_used,
                            state.prompt_tokens, state.completion_tokens, state.guardrail_stage, state.provider)
    await telemetry.log_query(
        db, chatbot_id=chatbot.id, user_id=user_id, channel=channel, mode=state.mode, status=state.status,
        latency_ms=state.latency_ms, model=state.model, provider=state.provider, fallback_used=state.fallback_used,
        prompt_tokens=state.prompt_tokens, completion_tokens=state.completion_tokens,
        retrieved_chunks=state.retrieved_chunks, guardrail_reason=state.guardrail_reason, error=state.error,
    )


async def run_chat(db: AsyncSession, chatbot: Chatbot, request: ChatRequest, *, channel: str = "api",
                   user_id: uuid.UUID | None = None, record_usage: bool = True) -> ChatResponse:
    """Non-streaming wrapper used by the JSON endpoint and the eval worker
    (pass record_usage=False for evals so they do not count as user traffic)."""
    tokens: list[str] = []
    response = ChatResponse(answer="")
    block_message = error_message = None
    events = chat_events(db, chatbot, request, channel=channel, user_id=user_id, record_usage=record_usage)
    async with aclosing(events):
        async for event, data in events:
            if event == "token":
                tokens.append(data["t"])
            elif event == "step":
                response.steps.append(ChatStep(**data))
            elif event == "sources":
                response.sources = [ChatSource(**source) for source in data]
            elif event == "error":
                error_message = data["message"]
            elif event == "done":
                response.mode, response.model, response.provider = data["mode"], data["model"], data.get("provider")
                response.fallback_used, response.latency_ms = data["fallback_used"], data["latency_ms"]
                response.blocked, block_message = data["blocked"], data.get("message")
    if error_message:
        raise ChatPipelineError(error_message)
    response.answer = "".join(tokens)
    if response.blocked:
        # Any text released before an output block is replaced by the block message.
        response.answer = block_message or response.answer
        response.sources = []
    return response


class ChatPipelineError(Exception):
    """Raised by run_chat when the pipeline emitted an error event."""
