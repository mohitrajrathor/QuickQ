import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, func, select

from app.api.deps import get_current_user, get_db, get_owned_chatbot
from app.models.api_key import APIKey
from app.models.chatbot import Chatbot
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.eval import EvalResult, EvalRun
from app.models.user import User
from app.schemas.chatbot import ChatbotCreate, ChatbotResponse, ChatbotUpdate

router = APIRouter()


def _normalize_emails(emails: list[str]) -> list[str]:
    return sorted({email.lower() for email in emails})


@router.post("", response_model=ChatbotResponse, status_code=status.HTTP_201_CREATED)
async def create_chatbot(
    body: ChatbotCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Chatbot:
    chatbot = Chatbot(
        user_id=current_user.id,
        name=body.name.strip(),
        instructions=body.instructions,
        welcome_message=body.welcome_message,
        access_type=body.access_type,
        allowed_emails=_normalize_emails(body.allowed_emails),
    )
    db.add(chatbot)
    await db.commit()
    await db.refresh(chatbot)
    return chatbot


@router.get("", response_model=list[ChatbotResponse])
async def list_chatbots(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ChatbotResponse]:
    doc_counts = (
        select(Document.chatbot_id, func.count().label("n")).group_by(Document.chatbot_id).subquery()
    )
    statement = (
        select(Chatbot, func.coalesce(doc_counts.c.n, 0))
        .outerjoin(doc_counts, doc_counts.c.chatbot_id == Chatbot.id)
        .where(Chatbot.user_id == current_user.id)
        .order_by(Chatbot.created_at.desc())
    )
    rows = (await db.execute(statement)).all()
    return [
        ChatbotResponse.model_validate(chatbot).model_copy(update={"document_count": count})
        for chatbot, count in rows
    ]


@router.get("/{chatbot_id}", response_model=ChatbotResponse)
async def get_chatbot(
    chatbot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Chatbot:
    return await get_owned_chatbot(chatbot_id, current_user, db)


@router.put("/{chatbot_id}", response_model=ChatbotResponse)
async def update_chatbot(
    chatbot_id: uuid.UUID,
    body: ChatbotUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Chatbot:
    chatbot = await get_owned_chatbot(chatbot_id, current_user, db)
    updates = body.model_dump(exclude_unset=True)
    if updates.get("allowed_emails") is not None:
        updates["allowed_emails"] = _normalize_emails(updates["allowed_emails"])
    for field, value in updates.items():
        if value is None and field != "welcome_message":
            continue
        setattr(chatbot, field, value)
    db.add(chatbot)
    await db.commit()
    await db.refresh(chatbot)
    return chatbot


@router.delete("/{chatbot_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chatbot(
    chatbot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    chatbot = await get_owned_chatbot(chatbot_id, current_user, db)
    documents = (await db.execute(select(Document).where(Document.chatbot_id == chatbot_id))).scalars().all()
    freed_bytes = sum(doc.size_bytes for doc in documents)
    run_ids = select(EvalRun.id).where(EvalRun.chatbot_id == chatbot_id)

    await db.execute(delete(Chunk).where(Chunk.chatbot_id == chatbot_id))
    await db.execute(delete(Document).where(Document.chatbot_id == chatbot_id))
    await db.execute(delete(APIKey).where(APIKey.chatbot_id == chatbot_id))
    await db.execute(delete(EvalResult).where(EvalResult.eval_run_id.in_(run_ids)))
    await db.execute(delete(EvalRun).where(EvalRun.chatbot_id == chatbot_id))
    current_user.storage_used_bytes = max(0, current_user.storage_used_bytes - freed_bytes)
    db.add(current_user)
    await db.delete(chatbot)
    await db.commit()
