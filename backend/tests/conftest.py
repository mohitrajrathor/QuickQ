"""Shared pytest setup.

- Runs fully offline: no GROQ key, no HF model downloads (tests mock the LLM/embedder/classifier).
- DB tests need a real Postgres+pgvector: set TEST_DATABASE_URL, e.g.
    TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5555/chatbot_saas_test
  The schema is created with `alembic upgrade head` (so migrations are tested too).
  Without it, tests marked `@pytest.mark.db` are skipped.
- Redis (rate limiting) uses DB 15 of REDIS_URL's server, flushed at session start.
"""

import os
import uuid

import pytest

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
ADMIN_EMAIL = "admin@quickq.example.com"
TEST_PASSWORD = "Sup3rSecret!"

os.environ["ENVIRONMENT"] = "testing"
os.environ["WARMUP_MODELS"] = "false"
os.environ["LOG_JSON"] = "false"
os.environ["AUTH_RATE_LIMIT_PER_MINUTE"] = "10000"
os.environ["CHAT_DAILY_LIMIT_PER_IDENTITY"] = "10000"
os.environ["EVAL_DAILY_QUESTIONS_PER_USER"] = "10000"
os.environ["GROQ_API_KEY"] = ""  # overrides any key in a local .env: tests never call Groq
os.environ["NIM_API_KEY"] = ""  # same for NVIDIA NIM (both accepted env names)
os.environ["NVIDIA_NIM_KEY"] = ""
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
if TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
else:
    # Unreachable on purpose so nothing touches a developer database by accident.
    os.environ["DATABASE_URL"] = "postgresql+asyncpg://nobody:nobody@127.0.0.1:1/quickq_no_test_db"

from httpx import ASGITransport, AsyncClient  # noqa: E402


def _migrate() -> None:
    from alembic.config import Config

    from alembic import command

    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config = Config(os.path.join(backend_dir, "alembic.ini"))
    config.set_main_option("script_location", os.path.join(backend_dir, "alembic"))
    command.upgrade(config, "head")


def _flush_redis() -> None:
    import redis

    try:
        redis.Redis.from_url(os.environ["REDIS_URL"], socket_connect_timeout=1).flushdb()
    except redis.RedisError:
        pass


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "db: needs TEST_DATABASE_URL (real Postgres + pgvector)")
    if TEST_DATABASE_URL:
        _migrate()
    _flush_redis()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip_db = pytest.mark.skip(reason="TEST_DATABASE_URL not set")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip_db)


@pytest.fixture(autouse=True)
def _fresh_platform_settings_cache():
    from app.services.platform_settings import invalidate_cache

    invalidate_cache()
    yield
    invalidate_cache()


@pytest.fixture
async def client():
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def db_session():
    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        yield session


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}@example.com"


async def register(ac: AsyncClient, email: str, password: str = TEST_PASSWORD) -> dict[str, str]:
    response = await ac.post("/api/v1/auth/register", json={"email": email, "password": password})
    if response.status_code == 400:  # already exists (persistent test DB)
        response = await ac.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code in (200, 201), response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
async def user_headers(client: AsyncClient) -> dict[str, str]:
    return await register(client, unique_email())


async def promote(email: str) -> None:
    """Grant admin the way operators do (scripts/promote_admin.py); sign-up never does."""
    from app.core.database import AsyncSessionLocal
    from scripts.promote_admin import set_admin

    async with AsyncSessionLocal() as session:
        assert await set_admin(session, email) is not None


@pytest.fixture
async def admin_headers(client: AsyncClient) -> dict[str, str]:
    headers = await register(client, ADMIN_EMAIL)
    await promote(ADMIN_EMAIL)
    return headers


@pytest.fixture
async def restore_platform_settings(db_session):
    """Snapshot admin-editable settings and restore them after the test."""
    from app.models.platform_setting import PlatformSettingRow
    from app.services.platform_settings import invalidate_cache

    row = await db_session.get(PlatformSettingRow, 1)
    snapshot = dict(row.data) if row else None
    yield
    await db_session.rollback()
    row = await db_session.get(PlatformSettingRow, 1)
    if snapshot is None and row is not None:
        await db_session.delete(row)
    elif snapshot is not None:
        row.data = snapshot
        db_session.add(row)
    await db_session.commit()
    invalidate_cache()
