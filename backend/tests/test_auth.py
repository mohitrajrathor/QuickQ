import pytest
from conftest import TEST_PASSWORD, register, unique_email

from app.core.security import create_access_token, create_refresh_token, decode_token


def test_jwt_tokens_have_type_and_expiry():
    user_id = "12345678-1234-5678-1234-567812345678"
    access = decode_token(create_access_token({"sub": user_id}))
    refresh = decode_token(create_refresh_token({"sub": user_id}))
    assert access["sub"] == user_id and access["type"] == "access" and "exp" in access
    assert refresh["type"] == "refresh"
    assert decode_token("not.a.jwt") is None


async def test_me_requires_token(client):
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_refresh_token_cannot_be_used_as_access(client):
    token = create_refresh_token({"sub": "12345678-1234-5678-1234-567812345678"})
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


async def test_weak_password_rejected(client):
    response = await client.post("/api/v1/auth/register", json={"email": unique_email(), "password": "1234567"})
    assert response.status_code == 422


@pytest.mark.db
async def test_register_login_me_refresh_flow(client):
    email = unique_email("flow")
    reg = await client.post("/api/v1/auth/register", json={"email": email.upper(), "password": TEST_PASSWORD})
    assert reg.status_code == 201
    assert {"access_token", "refresh_token"} <= set(reg.json())

    dup = await client.post("/api/v1/auth/register", json={"email": email, "password": TEST_PASSWORD})
    assert dup.status_code == 400

    login = await client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["email"] == email
    assert me["is_admin"] is False
    assert {"id", "email", "is_active", "is_admin", "created_at"} <= set(me)

    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": login.json()["refresh_token"]})
    assert refreshed.status_code == 200
    bad = await client.post("/api/v1/auth/refresh", json={"refresh_token": login.json()["access_token"]})
    assert bad.status_code == 401


@pytest.mark.db
async def test_login_errors_are_generic(client):
    email = unique_email("generic")
    await register(client, email)
    wrong_password = await client.post("/api/v1/auth/login", json={"email": email, "password": "Wrong-pass1"})
    unknown_user = await client.post("/api/v1/auth/login", json={"email": unique_email(), "password": "Wrong-pass1"})
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json() == {"detail": "Invalid email or password"}


@pytest.mark.db
async def test_signup_never_grants_admin(client):
    headers = await register(client, unique_email("would-be-admin"))
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["is_admin"] is False


@pytest.mark.db
async def test_signups_disabled_applies_to_every_email(client, admin_headers, restore_platform_settings):
    res = await client.put("/api/v1/admin/settings", json={"signups_enabled": False}, headers=admin_headers)
    assert res.status_code == 200, res.text
    blocked = await client.post("/api/v1/auth/register", json={"email": unique_email("late"), "password": TEST_PASSWORD})
    assert blocked.status_code == 403


@pytest.mark.db
async def test_promote_admin_cli_sets_flag_and_audits(db_session):
    from sqlmodel import select

    from app.models import AuditLog, User
    from scripts.promote_admin import set_admin

    email = unique_email("cli-admin")
    db_session.add(User(email=email, password_hash="x"))
    await db_session.commit()
    user = await set_admin(db_session, email.upper())
    assert user is not None and user.is_admin is True
    audit = (await db_session.execute(select(AuditLog).where(AuditLog.target == email))).scalars().all()
    assert [a.action for a in audit] == ["user.admin_cli"]
    assert await set_admin(db_session, unique_email("nobody")) is None


@pytest.mark.db
async def test_deactivated_user_cannot_login_or_use_token(client, db_session):
    from sqlmodel import select

    from app.models import User

    email = unique_email("inactive")
    headers = await register(client, email)
    user = (await db_session.execute(select(User).where(User.email == email))).scalars().one()
    user.is_active = False
    db_session.add(user)
    await db_session.commit()

    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert login.status_code == 403
