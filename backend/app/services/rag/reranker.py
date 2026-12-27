"""Lazy, process-wide flashrank cross-encoder reranker."""
import asyncio
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)

_ranker = None
_ranker_failed = False


def load_reranker():
    global _ranker, _ranker_failed
    if _ranker is None and not _ranker_failed:
        try:
            from flashrank import Ranker
            _ranker = Ranker(model_name=settings.RERANK_MODEL, cache_dir=settings.RERANK_CACHE_DIR)
        except Exception as exc:  # model download / onnx runtime issues
            _ranker_failed = True
            logger.warning("Reranker unavailable, skipping rerank: %s", exc)
    return _ranker


def _rerank_sync(query: str, chunks: list[dict], top_k: int) -> list[dict]:
    ranker = load_reranker()
    if ranker is None:
        return chunks[:top_k]
    from flashrank import RerankRequest
    passages = [{"id": idx, "text": chunk["content"]} for idx, chunk in enumerate(chunks)]
    ranked = ranker.rerank(RerankRequest(query=query, passages=passages))
    reranked = []
    for item in ranked[:top_k]:
        chunk = dict(chunks[item["id"]])
        chunk["score"] = round(float(item["score"]), 4)
        reranked.append(chunk)
    return reranked


async def rerank(query: str, chunks: list[dict], top_k: int) -> list[dict]:
    if len(chunks) <= 1:
        return chunks[:top_k]
    try:
        return await asyncio.to_thread(_rerank_sync, query, chunks, top_k)
    except Exception as exc:
        logger.warning("Rerank failed, using fused order: %s", exc)
        return chunks[:top_k]
