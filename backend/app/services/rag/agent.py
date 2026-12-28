"""Agentic retrieval: a bounded ReAct loop over LLM tool calling (Groq, or the NIM last-resort tier).

The agent plans, issues targeted searches (rewriting the question as needed), reflects on
coverage and stops via `final_answer`. The answer itself is written afterwards by the
standard generator, so streaming, citations and output guardrails are shared with standard mode.
"""
import json
import logging
import re
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.services.rag.llm_provider import LLM_EXCEPTIONS, LLMConfig, LLMResult, get_llm_client
from app.services.rag.prompt_builder import AGENT_TOOLS, build_agent_messages, format_search_results
from app.services.rag.reranker import rerank
from app.services.rag.retriever import RetrievalOptions, retrieve

logger = logging.getLogger(__name__)


@dataclass
class AgentState:
    chunks: list[dict] = field(default_factory=list)
    seen_ids: set[str] = field(default_factory=set)
    searches: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str | None = None
    provider: str | None = None  # sticky "nim" once any step was served by NIM
    fallback_used: bool = False

    def add_usage(self, result: LLMResult) -> None:
        self.prompt_tokens += result.prompt_tokens
        self.completion_tokens += result.completion_tokens
        self.model = result.model
        if result.provider and self.provider != "nim":
            self.provider = result.provider
        self.fallback_used = self.fallback_used or result.fallback_used

    def add_chunks(self, chunks: list[dict]) -> list[tuple[int, dict]]:
        """Deduplicate by chunk id; returns newly added chunks with their global number."""
        added = []
        for chunk in chunks:
            if chunk["id"] in self.seen_ids:
                continue
            self.seen_ids.add(chunk["id"])
            self.chunks.append(chunk)
            added.append((len(self.chunks), chunk))
        return added


def _step(step_type: str, detail: str) -> dict:
    return {"type": step_type, "detail": detail[:500]}


def _normalize(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def _parse_args(raw: str) -> dict:
    try:
        parsed = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _assistant_message(result: LLMResult) -> dict:
    return {
        "role": "assistant",
        "content": result.content or "",
        "tool_calls": [
            {"id": call["id"], "type": "function", "function": {"name": call["name"], "arguments": call["arguments"]}}
            for call in result.tool_calls
        ],
    }


def _tool_message(call: dict, content: str) -> dict:
    return {"role": "tool", "tool_call_id": call["id"], "name": call["name"], "content": content}


async def _search(db: AsyncSession, chatbot_id: uuid.UUID, query: str, options: RetrievalOptions,
                  state: AgentState) -> tuple[list[dict], str]:
    """Run one search, returning UI steps and the tool response text."""
    results = await retrieve(db, query, chatbot_id, options=options)
    state.searches += 1
    added = state.add_chunks(results)
    detail = f'"{query}": {len(results)} passages, {len(added)} new'
    return [_step("search", detail)], format_search_results(added)


async def _handle_calls(db: AsyncSession, chatbot_id: uuid.UUID, question: str, result: LLMResult,
                        options: RetrievalOptions, state: AgentState,
                        messages: list[dict], step_no: int) -> tuple[list[dict], bool]:
    """Execute tool calls from one model turn. Returns (steps, finished).
    First-turn queries are already shown in the plan step, so only later turns emit 'rewrite'."""
    steps, finished = [], False
    messages.append(_assistant_message(result))
    for index, call in enumerate(result.tool_calls):
        args = _parse_args(call["arguments"])
        if call["name"] == "final_answer":
            finished = True
            verdict = "sufficient" if args.get("sufficient", True) else "insufficient"
            steps.append(_step("reflect", f"Context {verdict}: {args.get('reason') or 'ready to answer'}"))
            messages.append(_tool_message(call, "ok"))
            continue
        query = str(args.get("query") or "").strip()
        if call["name"] != "search_knowledge_base" or not query or index >= settings.AGENT_MAX_SEARCHES_PER_STEP:
            messages.append(_tool_message(call, "Skipped: invalid or over the per-step search limit."))
            continue
        if step_no > 0 and _normalize(query) != _normalize(question):
            steps.append(_step("rewrite", f'Searching for "{query}"'))
        search_steps, content = await _search(db, chatbot_id, query, options, state)
        steps.extend(search_steps)
        messages.append(_tool_message(call, content))
    return steps, finished


def _first_thought(result: LLMResult, step_no: int) -> dict | None:
    thought = (result.content or "").strip()
    if step_no == 0:
        queries = [_parse_args(c["arguments"]).get("query") for c in result.tool_calls]
        planned = "; ".join(q for q in queries if q)
        return _step("plan", thought or (f"Plan: search for {planned}" if planned else "Plan: answer directly"))
    return _step("reflect", thought) if thought else None


async def run_agent(
    db: AsyncSession,
    chatbot_id: uuid.UUID,
    question: str,
    *,
    llm_config: LLMConfig,
    options: RetrievalOptions,
    max_steps: int,
    state: AgentState,
) -> AsyncIterator[dict]:
    """Yield UI steps; gathered context and token usage accumulate in `state`."""
    client = get_llm_client()
    messages = build_agent_messages(question)
    stop_note: str | None = "Step budget reached after {searches} searches; answering with gathered context"
    for step_no in range(max(1, max_steps)):
        try:
            result = await client.complete(
                messages, llm_config, tools=AGENT_TOOLS, tool_choice="auto",
                temperature=0.0, max_tokens=settings.AGENT_MAX_TOKENS_PER_STEP,
            )
        except LLM_EXCEPTIONS as exc:
            logger.warning("Agent step %d failed, answering with gathered context: %s", step_no, type(exc).__name__)
            stop_note = "Agent tool call failed; continuing with a direct search"
            break
        state.add_usage(result)
        thought = _first_thought(result, step_no)
        if thought:
            yield thought
        if not result.tool_calls:
            stop_note = None
            if state.searches and (not thought or thought["type"] != "reflect"):
                yield _step("reflect", f"Context sufficient after {state.searches} searches: ready to answer")
            break
        steps, finished = await _handle_calls(db, chatbot_id, question, result, options, state, messages, step_no)
        for step in steps:
            yield step
        if finished:
            stop_note = None
            break

    if stop_note:
        yield _step("reflect", stop_note.format(searches=state.searches))
    async for step in _ensure_context(db, chatbot_id, question, options, state):
        yield step


async def _ensure_context(db: AsyncSession, chatbot_id: uuid.UUID, question: str,
                          options: RetrievalOptions, state: AgentState) -> AsyncIterator[dict]:
    """Guarantee at least one search on the original question, then cap the context size."""
    if state.searches == 0:
        steps, _ = await _search(db, chatbot_id, question, options, state)
        for step in steps:
            yield step
    cap = settings.AGENT_MAX_CONTEXT_CHUNKS
    if len(state.chunks) <= cap:
        return
    if options.rerank:
        state.chunks = await rerank(question, state.chunks, cap)
    else:
        state.chunks = state.chunks[:cap]
