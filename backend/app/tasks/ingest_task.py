import asyncio
import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.core.database import AsyncSessionLocal
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.document_upload import DocumentUpload
from app.services.ingestion.chunker import chunk_text
from app.services.ingestion.embedder import get_embedder
from app.services.ingestion.extractor import extract_pages
from app.services.ingestion.vector_store import upsert_chunks
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


def _chunk_pages(pages: list[tuple[int | None, str]]) -> tuple[list[str], list[int | None]]:
    """Chunk each page separately so every chunk keeps the page number it came from."""
    chunks: list[str] = []
    page_numbers: list[int | None] = []
    for page, text in pages:
        for chunk in chunk_text(text):
            chunks.append(chunk)
            page_numbers.append(page)
    return chunks, page_numbers


async def _mark_failed(document_id: uuid.UUID, error: str) -> None:
    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, document_id)
        if not doc:
            return
        doc.status = "failed"
        doc.error_message = error[:1000]
        db.add(doc)
        await db.commit()


async def _stored_upload(db: AsyncSession, doc: Document) -> bytes | None:
    if doc.file_type == "url":
        return None
    upload = await db.get(DocumentUpload, doc.id)
    return upload.content if upload else None


async def _process_ingestion(document_id: uuid.UUID, file_bytes: bytes | None = None) -> None:
    async with AsyncSessionLocal() as db:
        doc = (await db.execute(select(Document).where(Document.id == document_id))).scalars().first()
        if not doc:
            return
        try:
            doc.status = "processing"
            db.add(doc)
            await db.commit()

            source_input = file_bytes or await _stored_upload(db, doc) or doc.source_url
            if not source_input:
                raise ValueError("No source content or URL available for ingestion")

            pages = await asyncio.to_thread(extract_pages, source_input, doc.file_type)
            chunks, page_numbers = _chunk_pages(pages)
            if not chunks:
                raise ValueError("No extractable text found (scanned or empty documents are not supported)")

            embeddings = await asyncio.to_thread(get_embedder().embed_texts, chunks)

            # Re-ingestion (retry) must not duplicate chunks; upsert_chunks commits both in one transaction.
            await db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
            await upsert_chunks(
                db=db,
                chunks_text=chunks,
                embeddings=embeddings,
                chatbot_id=doc.chatbot_id,
                document_id=doc.id,
                source=doc.filename or doc.source_url or "document",
                pages=page_numbers,
            )

            doc.status = "ready"
            doc.error_message = None
            db.add(doc)
            # The raw upload is only needed until ingestion succeeds.
            await db.execute(delete(DocumentUpload).where(DocumentUpload.document_id == doc.id))
            await db.commit()
        except Exception as exc:
            logger.warning("Ingestion failed", extra={"document_id": str(document_id), "error": str(exc)})
            await db.rollback()
            await _mark_failed(document_id, str(exc))


@celery_app.task(name="tasks.ingest_document")
def ingest_document_task(document_id_str: str, file_bytes: bytes | None = None) -> None:
    """Only the document id is sent; file bytes are read from document_uploads.
    `file_bytes` is accepted for messages queued by older API versions."""
    doc_id = uuid.UUID(document_id_str)
    asyncio.run(_process_ingestion(doc_id, file_bytes))
