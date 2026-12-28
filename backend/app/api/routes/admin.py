import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.deps import get_current_admin, get_db
from app.core import health
from app.core.config import settings
from app.models.audit_log import AuditLog
from app.models.chatbot import Chatbot
from app.models.document import Document
from app.models.query_log import QueryLog
from app.models.user import User
from app.schemas.admin import (
    AdminChatbotItem,
    AdminChatbotList,
    AdminChatbotUpdate,
    AdminUserItem,
    AdminUserList,
    AdminUserUpdate,
    AuditLogItem,
    AuditLogList,
    KpiRange,
    KpiResponse,
    QueryLogItem,
    QueryLogList,
    SystemStatus,
)
from app.services.admin_kpis import compute_kpis
from app.services.audit import add_audit_log
from app.services.platform_settings import (
    PlatformSettings,
    PlatformSettingsUpdate,
    get_platform_settings,
    update_platform_settings,
)

router = APIRouter()

_MAX_PAGE_SIZE = 100


def _offset(page: int, page_size: int) -> int:
    return (page - 1) * page_size


def _count_subquery(model, fk_column, parent_column):
    return select(func.count()).select_from(model).where(fk_column == parent_column).scalar_subquery()


@router.get("/kpis", response_model=KpiResponse)
async def get_kpis(
    kpi_range: KpiRange = Query(default="24h", alias="range"),
    _: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await compute_kpis(db, kpi_range)


@router.get("/users", response_model=AdminUserList)
async def list_users(
    search: str = Query(default="", max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=_MAX_PAGE_SIZE),
    _: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminUserList:
    filters = [User.email.ilike(f"%{search.strip()}%")] if search.strip() else []
    total = (await db.execute(select(func.count()).select_from(User).where(*filters))).scalar_one()
    chatbots = _count_subquery(Chatbot, Chatbot.user_id, User.id)
    queries = _count_subquery(QueryLog, QueryLog.user_id, User.id)
    statement = (
        select(User, chatbots, queries)
        .where(*filters)
        .order_by(User.created_at.desc())
        .offset(_offset(page, page_size))
        .limit(page_size)
    )
    rows = (await db.execute(statement)).all()
    items = [
        AdminUserItem(
            id=user.id, email=user.email, is_active=user.is_active, is_admin=user.is_admin,
            created_at=user.created_at, chatbots=chatbot_count, queries=query_count,
        )
        for user, chatbot_count, query_count in rows
    ]
    return AdminUserList(items=items, total=total)


@router.patch("/users/{user_id}", response_model=AdminUserItem)
async def update_user(
    user_id: uuid.UUID,
    body: AdminUserUpdate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminUserItem:
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == admin.id and (body.is_active is False or body.is_admin is False):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot deactivate or demote yourself")

    changes = {
        field: [getattr(user, field), value]
        for field, value in body.model_dump(exclude_none=True).items()
        if getattr(user, field) != value
    }
    for field, (_, value) in changes.items():
        setattr(user, field, value)
    if changes:
        db.add(user)
        add_audit_log(db, actor=admin, action="user.update", target=user.email, details=changes)
        await db.commit()
        await db.refresh(user)
    return await _user_item(db, user)


async def _user_item(db: AsyncSession, user: User) -> AdminUserItem:
    chatbots = (await db.execute(select(func.count()).where(Chatbot.user_id == user.id))).scalar_one()
    queries = (await db.execute(select(func.count()).where(QueryLog.user_id == user.id))).scalar_one()
    return AdminUserItem(
        id=user.id, email=user.email, is_active=user.is_active, is_admin=user.is_admin,
        created_at=user.created_at, chatbots=chatbots, queries=queries,
    )


def _chatbot_list_statement(filters: list):
    documents = _count_subquery(Document, Document.chatbot_id, Chatbot.id)
    queries = _count_subquery(QueryLog, QueryLog.chatbot_id, Chatbot.id)
    return select(Chatbot, User.email, documents, queries).join(User, User.id == Chatbot.user_id).where(*filters)


def _chatbot_item(chatbot: Chatbot, owner_email: str, documents: int, queries: int) -> AdminChatbotItem:
    return AdminChatbotItem(
        id=chatbot.id, name=chatbot.name, owner_email=owner_email, is_active=chatbot.is_active,
        access_type=chatbot.access_type, documents=documents, queries=queries, created_at=chatbot.created_at,
    )


@router.get("/chatbots", response_model=AdminChatbotList)
async def list_chatbots(
    search: str = Query(default="", max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=_MAX_PAGE_SIZE),
    _: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminChatbotList:
    term = search.strip()
    filters = [or_(Chatbot.name.ilike(f"%{term}%"), User.email.ilike(f"%{term}%"))] if term else []
    count_statement = select(func.count()).select_from(Chatbot).join(User, User.id == Chatbot.user_id).where(*filters)
    total = (await db.execute(count_statement)).scalar_one()
    statement = (
        _chatbot_list_statement(filters)
        .order_by(Chatbot.created_at.desc())
        .offset(_offset(page, page_size))
        .limit(page_size)
    )
    rows = (await db.execute(statement)).all()
    return AdminChatbotList(items=[_chatbot_item(*row) for row in rows], total=total)


@router.patch("/chatbots/{chatbot_id}", response_model=AdminChatbotItem)
async def update_chatbot(
    chatbot_id: uuid.UUID,
    body: AdminChatbotUpdate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminChatbotItem:
    chatbot = await db.get(Chatbot, chatbot_id)
    if not chatbot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chatbot not found")
    if chatbot.is_active != body.is_active:
        details = {"is_active": [chatbot.is_active, body.is_active], "name": chatbot.name}
        chatbot.is_active = body.is_active
        db.add(chatbot)
        add_audit_log(db, actor=admin, action="chatbot.update", target=str(chatbot.id), details=details)
        await db.commit()
    row = (await db.execute(_chatbot_list_statement([Chatbot.id == chatbot_id]))).one()
    return _chatbot_item(*row)


@router.get("/settings", response_model=PlatformSettings)
async def read_settings(
    _: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> PlatformSettings:
    return await get_platform_settings(db)


@router.put("/settings", response_model=PlatformSettings)
async def write_settings(
    body: PlatformSettingsUpdate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> PlatformSettings:
    return await update_platform_settings(db, body, actor=admin)


@router.get("/query-logs", response_model=QueryLogList)
async def list_query_logs(
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    mode: str | None = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=_MAX_PAGE_SIZE),
    _: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> QueryLogList:
    filters = []
    if status_filter:
        filters.append(QueryLog.status == status_filter)
    if mode:
        filters.append(QueryLog.mode == mode)
    total = (await db.execute(select(func.count()).select_from(QueryLog).where(*filters))).scalar_one()
    statement = (
        select(QueryLog, Chatbot.name)
        .outerjoin(Chatbot, Chatbot.id == QueryLog.chatbot_id)
        .where(*filters)
        .order_by(QueryLog.created_at.desc())
        .offset(_offset(page, page_size))
        .limit(page_size)
    )
    rows = (await db.execute(statement)).all()
    items = [
        QueryLogItem(
            id=log.id, created_at=log.created_at, chatbot_name=name, channel=log.channel, mode=log.mode,
            status=log.status, latency_ms=log.latency_ms, model=log.model, provider=log.provider,
            fallback_used=log.fallback_used,
            guardrail_reason=log.guardrail_reason,
        )
        for log, name in rows
    ]
    return QueryLogList(items=items, total=total)


@router.get("/audit-logs", response_model=AuditLogList)
async def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=_MAX_PAGE_SIZE),
    _: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AuditLogList:
    total = (await db.execute(select(func.count()).select_from(AuditLog))).scalar_one()
    statement = (
        select(AuditLog).order_by(AuditLog.created_at.desc()).offset(_offset(page, page_size)).limit(page_size)
    )
    logs = (await db.execute(statement)).scalars().all()
    items = [
        AuditLogItem(
            id=log.id, created_at=log.created_at, actor_email=log.actor_email,
            action=log.action, target=log.target, details=log.details or {},
        )
        for log in logs
    ]
    return AuditLogList(items=items, total=total)


@router.get("/system", response_model=SystemStatus)
async def system_status(_: User = Depends(get_current_admin)) -> SystemStatus:
    return SystemStatus(
        db=await health.check_db(),
        redis=await health.check_redis(),
        worker=await health.check_worker(),
        llm=await health.check_llm(),
        nim=await health.check_nim(),
        version=settings.VERSION,
        environment=settings.ENVIRONMENT,
    )
