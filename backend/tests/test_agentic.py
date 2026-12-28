import uuid

import groq
import pytest

from app.core.config import settings
from app.services.rag import agent
from app.services.rag.agent import AgentState, run_agent
from app.services.rag.llm_provider import LLMConfig
from app.services.rag.retriever import RetrievalOptions
from tests.test_rag_fakes import FakeLLMClient, chunk, status_error, tool_result

CONFIG = LLMConfig("openai/gpt-oss-120b", "openai/gpt-oss-20b", True)
OPTIONS = RetrievalOptions(top_k=3, hybrid=True, rerank=False)


@pytest.fixture
def searches(monkeypatch):
    log: list[str] = []
    corpus = {
        "pricing": [chunk("p1", "Pro plan costs $29"), chunk("shared", "Plans overview")],
        "limits": [chunk("l1", "Pro allows 10 bots"), chunk("shared", "Plans overview")],
    }

    async def fake_retrieve(db, query, chatbot_id, top_k=None, options=None):
        log.append(query)
        return next((hits for key, hits in corpus.items() if key in query.lower()), [])

    monkeypatch.setattr(agent, "retrieve", fake_retrieve)
    return log


def use_client(monkeypatch, client: FakeLLMClient) -> FakeLLMClient:
    monkeypatch.setattr(agent, "get_llm_client", lambda: client)
    return client


async def collect(question: str, max_steps: int = 4) -> tuple[list[dict], AgentState]:
    state = AgentState()
    steps = [s async for s in run_agent(None, uuid.uuid4(), question, llm_config=CONFIG,
                                        options=OPTIONS, max_steps=max_steps, state=state)]
    return steps, state


async def test_agent_plans_searches_dedupes_and_finishes(monkeypatch, searches):
    client = use_client(monkeypatch, FakeLLMClient([
        tool_result("I need pricing and limits.", [("search_knowledge_base", {"query": "Pro pricing"}),
                                                   ("search_knowledge_base", {"query": "Pro limits"})]),
        tool_result("Both facts found.", [("final_answer", {"sufficient": True, "reason": "pricing and limits covered"})]),
    ]))
    steps, state = await collect("How much is Pro and what are its limits?")

    types = [s["type"] for s in steps]
    assert types[0] == "plan" and steps[0]["detail"] == "I need pricing and limits."
    # first-turn queries are listed in the plan step, so they are not repeated as "rewrite"
    assert types.count("search") == 2 and "rewrite" not in types
    assert types[-1] == "reflect" and "sufficient" in steps[-1]["detail"]
    assert searches == ["Pro pricing", "Pro limits"]
    assert [c["id"] for c in state.chunks] == ["p1", "shared", "l1"]  # "shared" deduplicated
    assert len(client.complete_calls) == 2
    assert state.prompt_tokens == 100 and state.completion_tokens == 20
    # tool results were fed back with matching tool_call ids
    tool_messages = [m for m in client.complete_calls[1]["messages"] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_messages] == ["call_0", "call_1"]
    assert "No new passages" not in tool_messages[0]["content"]


async def test_agent_stops_at_step_budget(monkeypatch, searches):
    looping = [tool_result("", [("search_knowledge_base", {"query": f"pricing v{i}"})]) for i in range(10)]
    client = use_client(monkeypatch, FakeLLMClient(looping))
    steps, state = await collect("pricing?", max_steps=3)
    assert len(client.complete_calls) == 3
    assert steps[-1]["type"] == "reflect" and "Step budget reached" in steps[-1]["detail"]
    assert steps[0]["type"] == "plan" and "pricing v0" in steps[0]["detail"]


async def test_agent_plain_answer_ends_loop(monkeypatch, searches):
    use_client(monkeypatch, FakeLLMClient([tool_result("I can answer now.")]))
    steps, state = await collect("pricing?")
    # no tool searches happened, so the original question is searched as a safety net
    assert searches == ["pricing?"]
    assert [s["type"] for s in steps] == ["plan", "search"]
    assert state.chunks


async def test_agent_refined_query_is_a_rewrite_and_plain_stop_reflects(monkeypatch, searches):
    use_client(monkeypatch, FakeLLMClient([
        tool_result("", [("search_knowledge_base", {"query": "pricing"})]),
        tool_result("", [("search_knowledge_base", {"query": "Pro plan monthly price"})]),
        tool_result(""),
    ]))
    steps, _ = await collect("pricing")
    assert [s["type"] for s in steps] == ["plan", "search", "rewrite", "search", "reflect"]
    assert "after 2 searches" in steps[-1]["detail"]


async def test_agent_llm_failure_falls_back_to_plain_search(monkeypatch, searches):
    use_client(monkeypatch, FakeLLMClient([status_error(groq.BadRequestError, 400)]))
    steps, state = await collect("pricing?")
    assert searches == ["pricing?"]
    assert [c["id"] for c in state.chunks] == ["p1", "shared"]


async def test_agent_limits_searches_per_step_and_ignores_unknown_tools(monkeypatch, searches):
    monkeypatch.setattr(settings, "AGENT_MAX_SEARCHES_PER_STEP", 1)
    client = use_client(monkeypatch, FakeLLMClient([
        tool_result("", [("search_knowledge_base", {"query": "pricing"}),
                         ("search_knowledge_base", {"query": "limits"}),
                         ("delete_everything", {})]),
        tool_result("", [("final_answer", {"sufficient": False, "reason": "nothing more"})]),
    ]))
    steps, state = await collect("pricing")
    assert searches == ["pricing"]
    tool_messages = [m for m in client.complete_calls[1]["messages"] if m["role"] == "tool"]
    assert len(tool_messages) == 3  # every tool call id is answered
    assert "insufficient" in steps[-1]["detail"]
    assert "rewrite" not in [s["type"] for s in steps]  # query equals the question


async def test_agent_caps_context(monkeypatch):
    monkeypatch.setattr(settings, "AGENT_MAX_CONTEXT_CHUNKS", 2)

    async def many(db, query, chatbot_id, top_k=None, options=None):
        return [chunk(f"{query}-{i}", "x") for i in range(3)]

    monkeypatch.setattr(agent, "retrieve", many)
    use_client(monkeypatch, FakeLLMClient([tool_result("", [("search_knowledge_base", {"query": "a"})]),
                                           tool_result("", [("final_answer", {"sufficient": True, "reason": "ok"})])]))
    _, state = await collect("question")
    assert len(state.chunks) == 2


async def test_agent_runs_on_nim_tool_calls_and_marks_provider(monkeypatch, searches):
    nim_turns = [
        tool_result("", [("search_knowledge_base", {"query": "Pro pricing"})]),
        tool_result("", [("final_answer", {"sufficient": True})]),
    ]
    for turn in nim_turns:
        turn.model, turn.provider, turn.fallback_used = "qwen/qwen4-35b-a3b", "nim", True
    use_client(monkeypatch, FakeLLMClient(nim_turns))
    steps, state = await collect("How much is Pro?")
    assert searches == ["Pro pricing"]
    assert (state.provider, state.model, state.fallback_used) == ("nim", "qwen/qwen4-35b-a3b", True)
