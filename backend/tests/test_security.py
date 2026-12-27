import io
import socket
import zipfile

import httpx
import pytest
from conftest import register, unique_email

from app.core.config import settings
from app.core.security import (
    api_key_display_prefix,
    api_key_matches,
    burn_password_check,
    generate_api_key,
    hash_api_key,
    hash_password,
    verify_password,
)
from app.services.ingestion import extractor
from app.services.ingestion.extractor import (
    InvalidUploadError,
    UnsafeURLError,
    detect_file_type,
    fetch_url,
    resolve_public_host,
)


def _docx_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


# ---------------------------------------------------------------- hashing


def test_password_hash_roundtrip():
    hashed = hash_password("MySecretPass123")
    assert hashed != "MySecretPass123"
    assert verify_password("MySecretPass123", hashed)
    assert not verify_password("WrongPass", hashed)
    assert not verify_password("x", "not-a-bcrypt-hash")
    burn_password_check("anything")  # must not raise


def test_api_keys_are_sha256_and_constant_time_compared():
    plaintext, key_hash = generate_api_key()
    assert plaintext.startswith("sk_")
    assert len(key_hash) == 64 and key_hash == hash_api_key(plaintext)
    assert plaintext not in key_hash
    assert api_key_matches(plaintext, key_hash)
    assert not api_key_matches(plaintext + "x", key_hash)
    assert api_key_display_prefix(plaintext) == plaintext[:9]


# ---------------------------------------------------------------- upload validation


@pytest.mark.parametrize(
    ("filename", "content", "expected"),
    [
        ("doc.pdf", b"%PDF-1.7 rest", "pdf"),
        ("doc.DOCX", _docx_bytes(), "docx"),
        ("notes.txt", "héllo wörld".encode(), "txt"),
        ("readme.md", b"# Title\nbody", "md"),
    ],
)
def test_detect_file_type_accepts_valid(filename, content, expected):
    assert detect_file_type(filename, content) == expected


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("evil.exe", b"MZ\x90\x00"),
        ("fake.pdf", b"<html>not a pdf</html>"),
        ("fake.docx", b"PK\x03\x04garbage"),
        ("zip.docx", b"%PDF-1.4"),
        ("binary.txt", b"\x00\x01\x02\x03"),
        ("empty.txt", b""),
        ("noext", b"text"),
    ],
)
def test_detect_file_type_rejects_mismatch(filename, content):
    with pytest.raises(InvalidUploadError):
        detect_file_type(filename, content)


# ---------------------------------------------------------------- SSRF


def _fake_dns(mapping: dict[str, list[str]]):
    def getaddrinfo(host, port, *args, **kwargs):
        if host not in mapping:
            raise socket.gaierror("unknown host")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in mapping[host]]

    return getaddrinfo


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/x",
        "gopher://example.com",
        "http://127.0.0.1/admin",
        "http://localhost:8000/",
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://172.16.0.1/",
        "http://169.254.169.254/computeMetadata/v1/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://0.0.0.0/",
        "http://user:pass@example.com/",
    ],
)
def test_ssrf_blocks_unsafe_urls(url):
    with pytest.raises(UnsafeURLError):
        resolve_public_host(url)


def test_ssrf_blocks_hostnames_resolving_private(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({
        "internal.example": ["10.1.2.3"],
        "mixed.example": ["93.184.215.14", "127.0.0.1"],
        "metadata.google.internal": ["169.254.169.254"],
        "good.example": ["93.184.215.14"],
    }))
    for host in ("internal.example", "mixed.example", "metadata.google.internal", "nonexistent.example"):
        with pytest.raises(UnsafeURLError):
            resolve_public_host(f"https://{host}/")
    assert resolve_public_host("https://good.example/page") == ("good.example", "93.184.215.14")


def _mock_client_factory(handler):
    real_client = httpx.Client

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    return factory


def test_fetch_url_pins_ip_and_blocks_redirect_to_private(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"good.example": ["93.184.215.14"]}))
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.host, request.headers["host"], request.extensions.get("sni_hostname")))
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})

    monkeypatch.setattr(extractor.httpx, "Client", _mock_client_factory(handler))
    with pytest.raises(UnsafeURLError):
        fetch_url("https://good.example/start")
    assert seen == [("93.184.215.14", "good.example", "good.example")]


def test_fetch_url_enforces_size_and_content_type(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns({"good.example": ["93.184.215.14"]}))
    monkeypatch.setattr(settings, "URL_FETCH_MAX_MB", 1)
    responses = {
        "/big": httpx.Response(200, headers={"content-type": "text/html"}, content=b"a" * (1024 * 1024 + 1)),
        "/bin": httpx.Response(200, headers={"content-type": "application/octet-stream"}, content=b"x"),
        "/ok": httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"},
                              content=b"<html><script>x()</script><p>Hello QuickQ</p></html>"),
    }
    monkeypatch.setattr(extractor.httpx, "Client", _mock_client_factory(lambda r: responses[r.url.path]))
    with pytest.raises(ValueError, match="too large"):
        fetch_url("http://good.example/big")
    with pytest.raises(ValueError, match="content type"):
        fetch_url("http://good.example/bin")
    assert extractor.extract_url("http://good.example/ok") == "Hello QuickQ"


def test_extract_pages_plain_text():
    assert extractor.extract_pages(b"hello", "txt") == [(None, "hello")]
    assert extractor.extract(b"# md", "md") == "# md"
    with pytest.raises(ValueError):
        extractor.extract("not-bytes", "pdf")


# ---------------------------------------------------------------- HTTP-level hardening


async def test_security_headers(client, monkeypatch):
    response = await client.get("/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "strict-transport-security" not in response.headers

    embeddable = await client.get("/api/v1/chat/web/00000000-0000-0000-0000-000000000000/info")
    assert "x-frame-options" not in embeddable.headers

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    prod = await client.get("/health")
    assert prod.headers["strict-transport-security"].startswith("max-age=")


async def test_cors_is_restricted_to_configured_origins(client):
    allowed = settings.cors_origins[0]
    ok = await client.options(
        "/api/v1/auth/login",
        headers={"Origin": allowed, "Access-Control-Request-Method": "POST"},
    )
    assert ok.headers.get("access-control-allow-origin") == allowed
    evil = await client.options(
        "/api/v1/auth/login",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert evil.headers.get("access-control-allow-origin") is None


async def test_protected_routes_require_auth(client):
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    assert (await client.get("/api/v1/chatbots", headers={"Authorization": "Bearer garbage"})).status_code in (401, 503)
    assert (await client.get("/api/v1/admin/kpis")).status_code == 401


@pytest.mark.db
async def test_upload_rejects_spoofed_and_oversized_files(client, monkeypatch):
    headers = await register(client, unique_email("upload"))
    cb_id = (await client.post("/api/v1/chatbots", headers=headers, json={"name": "Upload Bot"})).json()["id"]
    url = f"/api/v1/chatbots/{cb_id}/documents"

    spoofed = await client.post(url, headers=headers, files={"file": ("x.pdf", b"MZ\x90 not pdf", "application/pdf")})
    assert spoofed.status_code == 400
    assert "does not match" in spoofed.json()["detail"]

    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    big = b"a" * (1024 * 1024 + 10)
    too_big = await client.post(url, headers=headers, files={"file": ("big.txt", big, "text/plain")})
    assert too_big.status_code == 413

    ssrf = await client.post(url, headers=headers, data={"source_url": "http://169.254.169.254/computeMetadata/v1/"})
    assert ssrf.status_code == 400
    assert "not allowed" in ssrf.json()["detail"]


@pytest.mark.db
async def test_api_key_auth_via_x_api_key_header(db_session):
    from fastapi import HTTPException

    from app.api.deps import get_api_key_record
    from app.models import APIKey, Chatbot, User

    user = User(email=unique_email("keyauth"), password_hash="x")
    db_session.add(user)
    await db_session.commit()
    chatbot = Chatbot(user_id=user.id, name="Key Bot")
    db_session.add(chatbot)
    await db_session.commit()
    plaintext, key_hash = generate_api_key()
    db_session.add(APIKey(chatbot_id=chatbot.id, user_id=user.id, key_name="k", key_hash=key_hash))
    await db_session.commit()

    record = await get_api_key_record(x_api_key=plaintext, credentials=None, db=db_session)
    assert record.chatbot_id == chatbot.id and record.last_used_at is not None
    for bad in ("sk_wrong", "not-a-key", ""):
        with pytest.raises(HTTPException) as exc:
            await get_api_key_record(x_api_key=bad, credentials=None, db=db_session)
        assert exc.value.status_code == 401


@pytest.mark.db
async def test_maintenance_mode_and_signup_toggle(client, admin_headers, restore_platform_settings):
    user_headers = await register(client, unique_email("maint"))
    put = await client.put("/api/v1/admin/settings", headers=admin_headers,
                           json={"maintenance_mode": True, "signups_enabled": False})
    assert put.status_code == 200

    blocked = await client.get("/api/v1/chatbots", headers=user_headers)
    assert blocked.status_code == 503
    assert blocked.headers["retry-after"]
    assert (await client.get("/api/v1/chatbots", headers=admin_headers)).status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=user_headers)).status_code == 200

    signup = await client.post("/api/v1/auth/register", json={"email": unique_email(), "password": "Sup3rSecret!"})
    assert signup.status_code == 403
