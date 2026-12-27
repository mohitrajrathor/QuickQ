from collections.abc import AsyncGenerator

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


def normalize_async_url(url: str) -> str:
    """Force the asyncpg driver. Supports Cloud SQL unix sockets:
    postgresql+asyncpg://user:pass@/db?host=/cloudsql/PROJECT:REGION:INSTANCE
    """
    for prefix in ("postgresql://", "postgres://", "postgresql+psycopg2://", "postgresql+psycopg://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix):]
    return url


def _engine_kwargs(null_pool: bool) -> dict:
    kwargs: dict = {"echo": settings.DB_ECHO, "pool_pre_ping": True}
    if null_pool:
        kwargs["poolclass"] = NullPool
        return kwargs
    kwargs["pool_size"] = settings.DB_POOL_SIZE
    kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW
    kwargs["pool_recycle"] = 1800
    return kwargs


def build_engine(null_pool: bool | None = None) -> AsyncEngine:
    if null_pool is None:
        null_pool = settings.ENVIRONMENT in ("testing", "development")
    url = make_url(normalize_async_url(settings.DATABASE_URL))
    return create_async_engine(url, **_engine_kwargs(null_pool))


engine = build_engine()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


def use_null_pool() -> None:
    """Rebind sessions to a NullPool engine. Used by Celery workers, where each task
    runs its own event loop via asyncio.run and pooled connections cannot be reused."""
    global engine
    engine = build_engine(null_pool=True)
    AsyncSessionLocal.configure(bind=engine)


async def get_async_db() -> AsyncGenerator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session
