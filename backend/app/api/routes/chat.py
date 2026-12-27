import json
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_chatbot_from_api_key, get_db, get_optional_user, maintenance_guard
from app.core.database import AsyncSessionLocal
from app.core.rate_limit import daily_chat_quota, rate_limit
from app.models.chatbot import Chatbot
from app.models.user import User
from app.schemas.chat import ChatbotPublicInfo, ChatRequest, ChatResponse
from app.services.platform_settings import get_platform_settings
from app.services.rag.pipeline import ChatPipelineError, chat_events, run_chat

router = APIRouter()

# The public widget never authenticates an API key, so only the API-key route may bucket by key.
_WEB_CHAT_DEPENDENCIES = [Depends(maintenance_guard), Depends(rate_limit("chat")), Depends(daily_chat_quota())]
_API_CHAT_DEPENDENCIES = [Depends(maintenance_guard), Depends(rate_limit("chat", by_api_key=True)),
                          Depends(daily_chat_quota(by_api_key=True))]
_SSE_RESPONSE_DOC = {200: {"content": {"text/event-stream": {}}}}

_SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


async def _active_chatbot(db: AsyncSession, chatbot_id: uuid.UUID) -> Chatbot:
    chatbot = await db.get(Chatbot, chatbot_id)
    if not chatbot or not chatbot.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chatbot not found or inactive")
    return chatbot


def _check_restricted_access(chatbot: Chatbot, user: User | None) -> None:
    if chatbot.access_type != "restricted":
        return
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required for restricted chatbot")
    allowed = {email.lower() for email in (chatbot.allowed_emails or [])}
    if user.id != chatbot.user_id and user.email.lower() not in allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Access denied: your email is not authorized for this chatbot")


def _sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _sse_stream(chatbot: Chatbot, body: ChatRequest, channel: str,
                      user_id: uuid.UUID | None) -> AsyncIterator[str]:
    # Own session: the stream outlives the request-scoped dependency session.
    async with AsyncSessionLocal() as db:
        events = chat_events(db, chatbot, body, channel=channel, user_id=user_id)
        async with aclosing(events):
            async for event, data in events:
                yield _sse(event, data)


async def _respond(db: AsyncSession, chatbot: Chatbot, body: ChatRequest, channel: str,
                   user_id: uuid.UUID | None):
    if body.stream:
        return StreamingResponse(_sse_stream(chatbot, body, channel, user_id),
                                 media_type="text/event-stream", headers=_SSE_HEADERS)
    try:
        return await run_chat(db, chatbot, body, channel=channel, user_id=user_id)
    except ChatPipelineError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.post("/{chatbot_id}", response_model=ChatResponse, dependencies=_API_CHAT_DEPENDENCIES,
             responses=_SSE_RESPONSE_DOC)
async def chat_with_api_key(
    chatbot_id: uuid.UUID,
    body: ChatRequest,
    chatbot: Chatbot = Depends(get_chatbot_from_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Server-to-server chat. Auth: `X-API-Key: sk_...`. Set `stream: true` for SSE."""
    if chatbot.id != chatbot_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "API key does not belong to this chatbot")
    return await _respond(db, chatbot, body, "api", None)


@router.post("/web/{chatbot_id}", response_model=ChatResponse, dependencies=_WEB_CHAT_DEPENDENCIES,
             responses=_SSE_RESPONSE_DOC)
async def chat_web_widget(
    chatbot_id: uuid.UUID,
    body: ChatRequest,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """Public widget chat; restricted chatbots require `Authorization: Bearer <access token>`."""
    chatbot = await _active_chatbot(db, chatbot_id)
    _check_restricted_access(chatbot, user)
    return await _respond(db, chatbot, body, "web", user.id if user else None)


@router.get("/web/{chatbot_id}/info", response_model=ChatbotPublicInfo)
async def chatbot_public_info(chatbot_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> ChatbotPublicInfo:
    chatbot = await _active_chatbot(db, chatbot_id)
    platform = await get_platform_settings(db)
    welcome = chatbot.welcome_message or f"Hi! I'm {chatbot.name}. Ask me anything about my knowledge base."
    return ChatbotPublicInfo(
        id=str(chatbot.id),
        name=chatbot.name,
        access_type=chatbot.access_type,
        agentic_enabled=platform.agentic_enabled,
        default_mode=platform.default_rag_mode if platform.agentic_enabled else "standard",
        welcome_message=welcome,
    )
