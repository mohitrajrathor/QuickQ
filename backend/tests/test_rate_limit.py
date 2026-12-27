import uuid

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.api.deps import get_db
from app.core import rate_limit as rl
from app.core.redis_client import get_redis
from app.core.security import create_access_token


async def _redis_available() -> bool:
    try:
        return bool(await get_redis().ping())
    except Exception:
        return False


async def _no_db():
    yield None


def _app(limit: int) -> FastAPI:
    app = FastAPI()
    scope = f"test-{uuid.uuid4().hex[:8]}"

    @app.get("/limited", dependencies=[Depends(rl.rate_limit(scope, limit=limit))])
    async def limited() -> dict:
        return {"ok": True}

    app.dependency_overrides[get_db] = _no_db
    return app


def _request(headers: dict[str, str], client_host: str = "203.0.113.9"):
    from starlette.requests import Request

    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": (client_host, 1234), "path": "/", "method": "GET"})


def test_identity_prefers_verified_key_then_user_then_ip(monkeypatch):
    monkeypatch.setattr(rl.settings, "TRUSTED_PROXY_HOPS", 1)
    assert rl.rate_limit_identity(_request({"X-API-Key": "sk_abc"}), verified_key="sk_abc").startswith("key:")
    # An unverified key header never picks the bucket (random keys would get a fresh one each time).
    assert rl.rate_limit_identity(_request({"X-API-Key": "sk_abc"})) == "ip:203.0.113.9"
    assert rl.rate_limit_identity(_request({"Authorization": "Bearer sk_abc"})) == "ip:203.0.113.9"
    user_id = str(uuid.uuid4())
    token = create_access_token({"sub": user_id})
    assert rl.rate_limit_identity(_request({"Authorization": f"Bearer {token}"})) == f"user:{user_id}"
    assert rl.rate_limit_identity(_request({})) == "ip:203.0.113.9"
    # Only the entry appended by the trusted proxy counts; a spoofed left-most entry is ignored.
    spoofed = _request({"X-Forwarded-For": "1.2.3.4, 198.51.100.7"})
    assert rl.rate_limit_identity(spoofed) == "ip:198.51.100.7"


async def test_sliding_window_counts_previous_bucket():
    if not await _redis_available():
        pytest.skip("Redis not available")
    identity = f"unit-{uuid.uuid4().hex}"
    window_start = 1_000_000 * rl.WINDOW_SECONDS
    for _ in range(5):
        allowed, _, _ = await rl.hit("unit", identity, 5, now=window_start + 50)
        assert allowed
    allowed, remaining, retry_after = await rl.hit("unit", identity, 5, now=window_start + 55)
    assert not allowed and remaining == 0 and 1 <= retry_after <= 5
    # Half way through the next minute, ~half of the previous bucket still counts (6 * 0.5 = 3).
    allowed, remaining, _ = await rl.hit("unit", identity, 5, now=window_start + rl.WINDOW_SECONDS + 30)
    assert allowed and remaining == 1


async def test_dependency_returns_429_with_headers():
    if not await _redis_available():
        pytest.skip("Redis not available")
    async with AsyncClient(transport=ASGITransport(app=_app(limit=2)), base_url="http://test") as ac:
        first = await ac.get("/limited")
        assert first.status_code == 200
        assert first.headers["x-ratelimit-limit"] == "2"
        assert first.headers["x-ratelimit-remaining"] in ("0", "1")
        await ac.get("/limited")
        blocked = await ac.get("/limited")
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert blocked.headers["x-ratelimit-remaining"] == "0"


async def test_fails_open_when_redis_down(monkeypatch):
    async def broken(*args, **kwargs):
        raise RedisConnectionError("down")

    monkeypatch.setattr(rl, "hit", broken)
    async with AsyncClient(transport=ASGITransport(app=_app(limit=1)), base_url="http://test") as ac:
        for _ in range(3):
            assert (await ac.get("/limited")).status_code == 200


async def test_disabled_flag_skips_limiting(monkeypatch):
    monkeypatch.setattr(rl.settings, "RATE_LIMIT_ENABLED", False)

    async def must_not_run(*args, **kwargs):
        raise AssertionError("limiter should be bypassed")

    monkeypatch.setattr(rl, "hit", must_not_run)
    async with AsyncClient(transport=ASGITransport(app=_app(limit=1)), base_url="http://test") as ac:
        assert (await ac.get("/limited")).status_code == 200


@pytest.mark.db
async def test_limit_comes_from_platform_settings(client, admin_headers, restore_platform_settings):
    if not await _redis_available():
        pytest.skip("Redis not available")
    response = await client.put("/api/v1/admin/settings", headers=admin_headers, json={"rate_limit_per_minute": 2})
    assert response.status_code == 200

    app = FastAPI()

    @app.get("/chat-like", dependencies=[Depends(rl.rate_limit(f"cfg-{uuid.uuid4().hex[:6]}"))])
    async def chat_like() -> dict:
        return {"ok": True}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        codes = [(await ac.get("/chat-like")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
