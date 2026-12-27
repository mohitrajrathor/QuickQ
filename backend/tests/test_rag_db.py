"""Hybrid retrieval against a real Postgres + pgvector (opt-in: set TEST_DATABASE_URL).

Runs inside a transaction that is rolled back, so it leaves no data behind.
"""
import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models.chatbot import Chatbot
from app.models.document import Document
from app.models.user import User
from app.services.ingestion import vector_store
from app.services.ingestion.vector_store import query_keyword_chunks, query_similar_chunks, upsert_chunks
from app.services.rag import retriever
from app.services.rag.retriever import RetrievalOptions

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = [pytest.mark.db, pytest.mark.skipif(not DB_URL, reason="TEST_DATABASE_URL not set")]

DOCS = [
    "The Pro plan costs 29 dollars per month and includes 10 chatbots.",
    "Rate limits are enforced per API key using a sliding window in Redis.",
    "Agentic mode plans multiple searches before answering.",
]


def _vector(index: int) -> list[float]:
    vec = [0.0] * 384
    vec[index] = 1.0
    return vec


@pytest.fixture
async def session():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        db = AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        yield db
        await db.close()
        await trans.rollback()
    await engine.dispose()


async def _seed(db: AsyncSession) -> uuid.UUID:
    user = User(email=f"rag_{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    db.add(user)
    await db.flush()
    bot = Chatbot(user_id=user.id, name="RAG DB Bot")
    db.add(bot)
    await db.flush()
    doc = Document(chatbot_id=bot.id, filename="kb.md", file_type="txt", size_bytes=10)
    db.add(doc)
    await db.flush()
    await upsert_chunks(db, DOCS, [_vector(i) for i in range(len(DOCS))], bot.id, doc.id, "kb.md", pages=[1, 2, 3])
    return bot.id


async def test_dense_and_keyword_search(session, monkeypatch):
    bot_id = await _seed(session)
    dense = await query_similar_chunks(session, _vector(1), bot_id, top_k=2)
    assert "Rate limits" in dense[0]["content"] and dense[0]["score"] == pytest.approx(1.0, abs=1e-3)
    assert dense[0]["page"] == 2

    monkeypatch.setattr(vector_store, "_has_tsv_column", None)
    keyword = await query_keyword_chunks(session, "How much does the Pro plan cost?", bot_id, top_k=3)
    assert keyword and "Pro plan" in keyword[0]["content"]


async def test_hybrid_retrieve_fuses_results(session, monkeypatch):
    bot_id = await _seed(session)

    async def embed(query):
        return _vector(2)  # dense side prefers the agentic chunk

    monkeypatch.setattr(retriever, "_embed_query", embed)
    results = await retriever.retrieve(session, "Pro plan price", bot_id,
                                       options=RetrievalOptions(top_k=2, hybrid=True, rerank=False))
    contents = " ".join(r["content"] for r in results)
    assert "Agentic mode" in contents and "Pro plan" in contents
    other_bot = await query_similar_chunks(session, _vector(0), uuid.uuid4(), top_k=5)
    assert other_bot == []  # tenant isolation by chatbot_id
    await session.execute(text("SELECT 1"))
