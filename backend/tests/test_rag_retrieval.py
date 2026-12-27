import uuid

import pytest

from app.services.ingestion.vector_store import build_or_tsquery
from app.services.rag import retriever
from app.services.rag.prompt_builder import NO_ANSWER_MESSAGE, build_prompt, build_system_prompt, format_sources
from app.services.rag.retriever import RetrievalOptions, reciprocal_rank_fusion
from tests.test_rag_fakes import chunk


def test_rrf_rewards_chunks_found_by_both_retrievers():
    dense = [chunk("a", "A"), chunk("b", "B"), chunk("c", "C")]
    sparse = [chunk("c", "C"), chunk("d", "D")]
    fused = reciprocal_rank_fusion([dense, sparse], k=60)
    assert [c["id"] for c in fused][0] == "c"  # rank 3 + rank 1 beats a single rank 1
    assert {c["id"] for c in fused} == {"a", "b", "c", "d"}
    assert fused[0]["score"] == pytest.approx(1 / 63 + 1 / 61, abs=1e-4)


def test_or_tsquery_is_sanitized():
    assert build_or_tsquery("What's the price & plan; DROP TABLE?") == "what | the | price | plan | drop | table"
    assert build_or_tsquery("!!! ??") == ""


@pytest.fixture
def fake_search(monkeypatch):
    calls = {"dense": 0, "sparse": 0, "rerank": 0}

    async def dense(db, vector, chatbot_id, top_k=None):
        calls["dense"] += 1
        calls["dense_k"] = top_k
        return [chunk("a", "alpha"), chunk("b", "beta")]

    async def sparse(db, text, chatbot_id, top_k=None):
        calls["sparse"] += 1
        return [chunk("b", "beta"), chunk("c", "gamma")]

    async def fake_rerank(query, chunks, top_k):
        calls["rerank"] += 1
        return list(reversed(chunks))[:top_k]

    async def embed(text):
        return [0.0] * 384

    monkeypatch.setattr(retriever, "query_similar_chunks", dense)
    monkeypatch.setattr(retriever, "query_keyword_chunks", sparse)
    monkeypatch.setattr(retriever, "rerank", fake_rerank)
    monkeypatch.setattr(retriever, "_embed_query", embed)
    return calls


async def test_retrieve_hybrid_with_rerank(fake_search):
    results = await retriever.retrieve(None, "q", uuid.uuid4(), options=RetrievalOptions(top_k=2))
    assert fake_search["dense"] == fake_search["sparse"] == fake_search["rerank"] == 1
    assert fake_search["dense_k"] > 2  # candidates over-fetched before fusion
    assert len(results) == 2


async def test_retrieve_dense_only(fake_search):
    results = await retriever.retrieve(None, "q", uuid.uuid4(), options=RetrievalOptions(top_k=1, hybrid=False, rerank=False))
    assert fake_search["sparse"] == 0 and fake_search["rerank"] == 0
    assert fake_search["dense_k"] == 1
    assert [r["id"] for r in results] == ["a"]


def test_prompt_numbers_sources_and_requires_citations():
    chunks = [chunk("1", "Python is a language.", "py.txt"), chunk("2", "FastAPI builds APIs.", "docs.pdf")]
    system_prompt, user_prompt = build_prompt("You are a helpful assistant.", chunks, "What is Python?", canary="QQ-x")
    assert system_prompt.startswith("You are a helpful assistant.")
    assert "[1]" in system_prompt and "QQ-x" in system_prompt and NO_ANSWER_MESSAGE in system_prompt
    assert "[1] Source: py.txt\nPython is a language." in user_prompt
    assert "[2] Source: docs.pdf" in user_prompt
    assert user_prompt.endswith("QUESTION:\nWhat is Python?")


def test_prompt_empty_context_and_unique_canary():
    assert format_sources([]) == "[No relevant documents found]"
    assert build_system_prompt("x", "QQ-a") != build_system_prompt("x", "QQ-b")
