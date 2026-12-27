import logging
import re
import uuid

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.core.config import settings
from app.models.chunk import Chunk

logger = logging.getLogger(__name__)

_WORD_PATTERN = re.compile(r"[A-Za-z0-9]{2,}")
_has_tsv_column: bool | None = None


async def upsert_chunks(
    db: AsyncSession,
    chunks_text: list[str],
    embeddings: list[list[float]],
    chatbot_id: uuid.UUID,
    document_id: uuid.UUID,
    source: str,
    pages: list[int | None] | None = None,
) -> None:
    page_numbers = pages or [None] * len(chunks_text)
    chunk_objects = [
        Chunk(
            chatbot_id=chatbot_id,
            document_id=document_id,
            chunk_index=idx,
            content=text_value,
            embedding=emb,
            source=source,
            page=page,
        )
        for idx, (text_value, emb, page) in enumerate(zip(chunks_text, embeddings, page_numbers, strict=True))
    ]
    db.add_all(chunk_objects)
    await db.commit()


async def delete_by_document(db: AsyncSession, document_id: uuid.UUID) -> None:
    statement = delete(Chunk).where(Chunk.document_id == document_id)
    await db.execute(statement)
    await db.commit()


async def delete_by_chatbot(db: AsyncSession, chatbot_id: uuid.UUID) -> None:
    statement = delete(Chunk).where(Chunk.chatbot_id == chatbot_id)
    await db.execute(statement)
    await db.commit()


def _chunk_to_dict(chunk: Chunk, score: float | None) -> dict:
    return {
        "id": str(chunk.id),
        "content": chunk.content,
        "source": chunk.source,
        "page": chunk.page,
        "chunk_index": chunk.chunk_index,
        "document_id": str(chunk.document_id),
        "score": score,
    }


async def query_similar_chunks(
    db: AsyncSession,
    query_embedding: list[float],
    chatbot_id: uuid.UUID,
    top_k: int | None = None
) -> list[dict]:
    """Dense search: pgvector cosine distance (HNSW index). score = cosine similarity."""
    k = top_k or settings.TOP_K
    distance = Chunk.embedding.cosine_distance(query_embedding).label("distance")
    statement = (
        select(Chunk, distance)
        .where(Chunk.chatbot_id == chatbot_id)
        .order_by(distance)
        .limit(k)
    )
    result = await db.execute(statement)
    return [_chunk_to_dict(chunk, round(1.0 - float(dist), 4)) for chunk, dist in result.all()]


def build_or_tsquery(query_text: str) -> str:
    """Turn free text into an OR tsquery ("a | b | c") so long questions still match."""
    words = list(dict.fromkeys(w.lower() for w in _WORD_PATTERN.findall(query_text)))
    return " | ".join(words[:32])


async def _tsv_column_exists(db: AsyncSession) -> bool:
    global _has_tsv_column
    if _has_tsv_column is None:
        result = await db.execute(text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'chunks' AND column_name = 'content_tsv'"
        ))
        _has_tsv_column = result.first() is not None
    return _has_tsv_column


async def query_keyword_chunks(
    db: AsyncSession,
    query_text: str,
    chatbot_id: uuid.UUID,
    top_k: int | None = None
) -> list[dict]:
    """Sparse search: Postgres full-text ranking (ts_rank_cd). Uses the generated
    content_tsv column + GIN index when present, otherwise computes to_tsvector on the fly."""
    tsquery = build_or_tsquery(query_text)
    if not tsquery:
        return []
    k = top_k or settings.TOP_K
    try:
        tsv = "content_tsv" if await _tsv_column_exists(db) else "to_tsvector('english', content)"
        sql = text(
            f"SELECT id, ts_rank_cd({tsv}, q) AS rank "
            "FROM chunks, to_tsquery('english', :tsquery) AS q "
            f"WHERE chatbot_id = :chatbot_id AND {tsv} @@ q "
            "ORDER BY rank DESC LIMIT :k"
        )
        rows = (await db.execute(sql, {"tsquery": tsquery, "chatbot_id": chatbot_id, "k": k})).all()
    except SQLAlchemyError as exc:
        logger.warning("Keyword search failed, continuing with dense only: %s", type(exc).__name__)
        return []
    if not rows:
        return []
    ranks = {row.id: float(row.rank) for row in rows}
    chunks = (await db.execute(select(Chunk).where(Chunk.id.in_(list(ranks))))).scalars().all()
    ordered = sorted(chunks, key=lambda c: ranks[c.id], reverse=True)
    return [_chunk_to_dict(c, round(ranks[c.id], 4)) for c in ordered]
