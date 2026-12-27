"""Hybrid retrieval: pgvector dense + Postgres full-text, fused with RRF, optional rerank."""
import asyncio
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.services.ingestion.embedder import get_embedder
from app.services.ingestion.vector_store import query_keyword_chunks, query_similar_chunks
from app.services.rag.reranker import rerank


@dataclass
class RetrievalOptions:
    top_k: int
    hybrid: bool = True
    rerank: bool = True


def reciprocal_rank_fusion(result_lists: list[list[dict]], k: int | None = None) -> list[dict]:
    """Fuse ranked lists by sum(1 / (k + rank)). Chunks are matched by id."""
    rrf_k = k or settings.RRF_K
    scores: dict[str, float] = {}
    chunks: dict[str, dict] = {}
    for results in result_lists:
        for rank, chunk in enumerate(results, start=1):
            chunk_id = chunk["id"]
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (rrf_k + rank)
            chunks.setdefault(chunk_id, chunk)
    fused = []
    for chunk_id in sorted(scores, key=scores.get, reverse=True):
        chunk = dict(chunks[chunk_id])
        chunk["score"] = round(scores[chunk_id], 4)
        fused.append(chunk)
    return fused


async def _embed_query(query_text: str) -> list[float]:
    return await asyncio.to_thread(get_embedder().embed_query, query_text)


async def retrieve(
    db: AsyncSession,
    query_text: str,
    chatbot_id: uuid.UUID,
    top_k: int | None = None,
    options: RetrievalOptions | None = None,
) -> list[dict]:
    options = options or RetrievalOptions(top_k=top_k or settings.TOP_K)
    k = top_k or options.top_k
    use_candidates = options.hybrid or options.rerank
    candidate_k = k * settings.RAG_CANDIDATE_MULTIPLIER if use_candidates else k

    query_vector = await _embed_query(query_text)
    dense = await query_similar_chunks(db, query_vector, chatbot_id, top_k=candidate_k)
    if options.hybrid:
        sparse = await query_keyword_chunks(db, query_text, chatbot_id, top_k=candidate_k)
        candidates = reciprocal_rank_fusion([dense, sparse])
    else:
        candidates = dense

    if options.rerank:
        return await rerank(query_text, candidates[: settings.RERANK_MAX_CANDIDATES], k)
    return candidates[:k]
