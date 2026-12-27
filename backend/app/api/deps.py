import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.database import get_async_db
from app.core.security import API_KEY_PREFIX, api_key_matches, decode_token, hash_api_key
from app.models.api_key import APIKey
from app.models.chatbot import Chatbot
from app.models.user import User
from app.services.platform_settings import get_platform_settings

bearer_scheme = HTTPBearer(auto_error=False)

MAINTENANCE_MESSAGE = "QuickQ is undergoing scheduled maintenance. Please try again shortly."


async def get_db() -> AsyncGenerator[AsyncSession]:
    async for session in get_async_db():
        yield session


def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_user_from_token(token: str | None, db: AsyncSession) -> User | None:
    """Resolve an access token to an active user, or None. Never raises."""
    if not token:
        return None
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        return None
    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except ValueError:
        return None
    user = await db.get(User, user_id)
    if not user or not user.is_active:
        return None
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    token = credentials.credentials if credentials else None
    user = await get_user_from_token(token, db)
    if user is None:
        raise _credentials_exception()
    return user


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    token = credentials.credentials if credentials else None
    if token and token.startswith(API_KEY_PREFIX):
        return None
    return await get_user_from_token(token, db)


async def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")
    return current_user


async def maintenance_guard(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Router-level dependency: return 503 for non-admins while maintenance_mode is on."""
    platform = await get_platform_settings(db)
    if not platform.maintenance_mode:
        return
    token = credentials.credentials if credentials else None
    user = await get_user_from_token(token, db)
    if user is not None and user.is_admin:
        return
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=MAINTENANCE_MESSAGE,
        headers={"Retry-After": "300"},
    )


def _extract_api_key(x_api_key: str | None, credentials: HTTPAuthorizationCredentials | None) -> str | None:
    if x_api_key:
        return x_api_key.strip()
    if credentials and credentials.credentials.startswith(API_KEY_PREFIX):
        return credentials.credentials
    return None


async def get_api_key_record(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> APIKey:
    """Authenticate an API key sent as `X-API-Key: sk_...` (or `Authorization: Bearer sk_...`)."""
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key",
        headers={"WWW-Authenticate": "ApiKey"},
    )
    plaintext = _extract_api_key(x_api_key, credentials)
    if not plaintext or not plaintext.startswith(API_KEY_PREFIX) or len(plaintext) > 128:
        raise invalid

    statement = select(APIKey).where(APIKey.key_hash == hash_api_key(plaintext), APIKey.is_active == True)  # noqa: E712
    api_key_obj = (await db.execute(statement)).scalars().first()
    if not api_key_obj or not api_key_matches(plaintext, api_key_obj.key_hash):
        raise invalid

    api_key_obj.last_used_at = datetime.now(UTC)
    db.add(api_key_obj)
    await db.commit()
    return api_key_obj


async def get_chatbot_from_api_key(
    api_key_obj: APIKey = Depends(get_api_key_record),
    db: AsyncSession = Depends(get_db),
) -> Chatbot:
    chatbot = await db.get(Chatbot, api_key_obj.chatbot_id)
    if not chatbot or not chatbot.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chatbot not found or inactive")
    return chatbot


async def get_owned_chatbot(chatbot_id: uuid.UUID, user: User, db: AsyncSession) -> Chatbot:
    """Load a chatbot owned by `user` or raise 404 (no existence leak for other tenants)."""
    result = await db.execute(select(Chatbot).where(Chatbot.id == chatbot_id, Chatbot.user_id == user.id))
    chatbot = result.scalars().first()
    if not chatbot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chatbot not found")
    return chatbot
