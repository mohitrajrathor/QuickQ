import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import settings

API_KEY_PREFIX = "sk_"
# Precomputed hash used to keep login timing constant when the email does not exist.
_DUMMY_PASSWORD_HASH = bcrypt.hashpw(b"quickq-timing-equalizer", bcrypt.gensalt()).decode("utf-8")


def hash_password(password: str) -> str:
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def burn_password_check(plain_password: str) -> None:
    """Spend the same bcrypt time as a real check (prevents user enumeration by timing)."""
    verify_password(plain_password, _DUMMY_PASSWORD_HASH)


def _create_token(data: dict, token_type: str, expires_delta: timedelta) -> str:
    to_encode = data.copy()
    now = datetime.now(UTC)
    to_encode.update({"exp": now + expires_delta, "iat": now, "type": token_type})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    delta = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return _create_token(data, "access", delta)


def create_refresh_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Refresh tokens carry a unique jti so logout can revoke them."""
    delta = expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    return _create_token({**data, "jti": secrets.token_hex(16)}, "refresh", delta)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except jwt.PyJWTError:
        return None


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def api_key_matches(api_key: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_api_key(api_key), stored_hash)


def generate_api_key() -> tuple[str, str]:
    plaintext_key = f"{API_KEY_PREFIX}{secrets.token_hex(24)}"
    return plaintext_key, hash_api_key(plaintext_key)


def api_key_display_prefix(plaintext_key: str) -> str:
    return plaintext_key[: len(API_KEY_PREFIX) + 6]
