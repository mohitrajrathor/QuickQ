import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.core.rate_limit import rate_limit
from app.core.security import (
    burn_password_check,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.platform_settings import get_platform_settings

logger = logging.getLogger(__name__)
router = APIRouter()

_auth_rate_limit = rate_limit("auth", limit=settings.AUTH_RATE_LIMIT_PER_MINUTE)
INVALID_LOGIN = "Invalid email or password"


def _issue_tokens(user: User) -> TokenResponse:
    subject = {"sub": str(user.id)}
    return TokenResponse(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
        token_type="bearer",
    )


async def _find_user(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email.lower()))
    return result.scalars().first()


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_auth_rate_limit)],
)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    email = body.email.lower()
    is_bootstrap_admin = email in settings.ADMIN_EMAILS
    platform = await get_platform_settings(db)
    if not platform.signups_enabled and not is_bootstrap_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="New sign-ups are currently disabled")
    if await _find_user(db, email):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An account with this email already exists")

    user = User(email=email, password_hash=hash_password(body.password), is_admin=is_bootstrap_admin)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="An account with this email already exists"
        ) from exc
    await db.refresh(user)
    logger.info("user registered", extra={"user_id": str(user.id), "is_admin": user.is_admin})
    return _issue_tokens(user)


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(_auth_rate_limit)])
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    user = await _find_user(db, body.email)
    if user is None:
        burn_password_check(body.password)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_LOGIN)
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_LOGIN)
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account has been deactivated")
    return _issue_tokens(user)


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(_auth_rate_limit)])
async def refresh_tokens(body: RefreshRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    invalid = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")
    payload = decode_token(body.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise invalid
    try:
        user = await db.get(User, uuid.UUID(str(payload.get("sub"))))
    except ValueError as exc:
        raise invalid from exc
    if not user or not user.is_active:
        raise invalid
    return _issue_tokens(user)


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
