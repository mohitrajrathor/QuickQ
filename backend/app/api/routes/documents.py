import asyncio
import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.api.deps import get_current_user, get_db, get_owned_chatbot
from app.core.config import settings
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.document_upload import DocumentUpload
from app.models.user import User
from app.schemas.document import DocumentResponse
from app.services.ingestion.extractor import InvalidUploadError, UnsafeURLError, detect_file_type, resolve_public_host
from app.services.platform_settings import get_platform_settings
from app.tasks.ingest_task import _process_ingestion, ingest_document_task

logger = logging.getLogger(__name__)
router = APIRouter()

_URL_NOMINAL_BYTES = 1024
_MAX_URL_LENGTH = 2048
QUEUE_UNAVAILABLE = "The ingestion queue is unavailable. Delete the document and upload it again in a few minutes."


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


async def _read_upload(file: UploadFile) -> bytes:
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    contents = await file.read(limit + 1)
    if len(contents) > limit:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File is too large (maximum {settings.MAX_UPLOAD_MB} MB)",
        )
    return contents


async def _validate_source_url(source_url: str) -> str:
    url = source_url.strip()
    if len(url) > _MAX_URL_LENGTH:
        raise _bad_request("URL is too long")
    try:
        await asyncio.to_thread(resolve_public_host, url)
    except UnsafeURLError as exc:
        raise _bad_request(f"URL not allowed: {exc}") from exc
    return url


async def _enforce_limits(db: AsyncSession, user: User, chatbot_id: uuid.UUID, size: int) -> None:
    platform = await get_platform_settings(db)
    count_statement = select(func.count()).select_from(Document).where(Document.chatbot_id == chatbot_id)
    document_count = (await db.execute(count_statement)).scalar_one()
    if document_count >= platform.max_documents_per_chatbot:
        raise _bad_request(f"Document limit reached ({platform.max_documents_per_chatbot} per chatbot)")
    max_storage = settings.MAX_STORAGE_PER_USER_MB * 1024 * 1024
    if user.storage_used_bytes + size > max_storage:
        raise _bad_request(f"Storage limit exceeded (maximum {settings.MAX_STORAGE_PER_USER_MB} MB per user)")


async def _dispatch_ingestion(background_tasks: BackgroundTasks, db: AsyncSession, doc: Document) -> None:
    """Queue ingestion by document id only (the bytes are in document_uploads)."""
    if settings.TASKS_INLINE:
        background_tasks.add_task(_process_ingestion, doc.id)
        return
    try:
        ingest_document_task.delay(str(doc.id))
    except Exception:
        if settings.TASKS_INPROCESS_FALLBACK:
            logger.warning("Celery unavailable; ingesting in-process", extra={"document_id": str(doc.id)})
            background_tasks.add_task(_process_ingestion, doc.id)
            return
        logger.error("Celery unavailable; ingestion not queued", extra={"document_id": str(doc.id)})
        doc.status, doc.error_message = "failed", QUEUE_UNAVAILABLE
        db.add(doc)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=QUEUE_UNAVAILABLE) from None


@router.post("/{chatbot_id}/documents", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    chatbot_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile | None = File(default=None),
    source_url: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Document:
    await get_owned_chatbot(chatbot_id, current_user, db)
    if not file and not source_url:
        raise _bad_request("Either a file upload or a source_url must be provided")

    filename, contents, url = None, None, None
    if file:
        filename = (file.filename or "uploaded_file")[:255]
        contents = await _read_upload(file)
        try:
            file_type = detect_file_type(filename, contents)
        except InvalidUploadError as exc:
            raise _bad_request(str(exc)) from exc
        size = len(contents)
    else:
        url = await _validate_source_url(source_url)
        file_type, size = "url", _URL_NOMINAL_BYTES

    await _enforce_limits(db, current_user, chatbot_id, size)
    doc = Document(
        chatbot_id=chatbot_id, filename=filename, source_url=url, file_type=file_type, size_bytes=size, status="pending"
    )
    db.add(doc)
    await db.flush()
    if contents is not None:
        db.add(DocumentUpload(document_id=doc.id, content=contents))
    current_user.storage_used_bytes += size
    db.add(current_user)
    await db.commit()
    await db.refresh(doc)

    await _dispatch_ingestion(background_tasks, db, doc)
    return doc


@router.get("/{chatbot_id}/documents", response_model=list[DocumentResponse])
async def list_documents(
    chatbot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Document]:
    await get_owned_chatbot(chatbot_id, current_user, db)
    statement = select(Document).where(Document.chatbot_id == chatbot_id).order_by(Document.created_at.desc())
    result = await db.execute(statement)
    return list(result.scalars().all())


async def _get_document(db: AsyncSession, chatbot_id: uuid.UUID, doc_id: uuid.UUID) -> Document:
    statement = select(Document).where(Document.id == doc_id, Document.chatbot_id == chatbot_id)
    doc = (await db.execute(statement)).scalars().first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


@router.get("/{chatbot_id}/documents/{doc_id}", response_model=DocumentResponse)
async def get_document(
    chatbot_id: uuid.UUID,
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Document:
    await get_owned_chatbot(chatbot_id, current_user, db)
    return await _get_document(db, chatbot_id, doc_id)


@router.delete("/{chatbot_id}/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    chatbot_id: uuid.UUID,
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await get_owned_chatbot(chatbot_id, current_user, db)
    doc = await _get_document(db, chatbot_id, doc_id)
    current_user.storage_used_bytes = max(0, current_user.storage_used_bytes - doc.size_bytes)
    db.add(current_user)
    await db.execute(delete(Chunk).where(Chunk.document_id == doc_id))
    await db.delete(doc)
    await db.commit()
