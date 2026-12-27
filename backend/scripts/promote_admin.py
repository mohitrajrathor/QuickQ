"""Grant or revoke platform admin for an existing account (out-of-band admin bootstrap).

Sign-up never grants admin, because email ownership is not verified. Run this with database
access after the owner has registered and confirmed they can sign in.

Usage (from backend/, against DATABASE_URL):
    uv run python -m scripts.promote_admin owner@example.com
    uv run python -m scripts.promote_admin owner@example.com --revoke
On Cloud Run, execute the migrate job with overridden args, e.g.
    gcloud run jobs execute quickq-migrate --region asia-south1 --wait \\
      --args=-m,scripts.promote_admin,owner@example.com --command=python
"""
import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402
from sqlmodel import func, select  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.audit import add_audit_log  # noqa: E402


async def set_admin(db: AsyncSession, email: str, is_admin: bool = True) -> User | None:
    """Set is_admin on the user with this email. Returns the user, or None if not registered."""
    statement = select(User).where(func.lower(User.email) == email.strip().lower())
    user = (await db.execute(statement)).scalars().first()
    if user is None:
        return None
    if user.is_admin != is_admin:
        user.is_admin = is_admin
        db.add(user)
        add_audit_log(db, actor=user, action="user.admin_cli", target=user.email, details={"is_admin": is_admin, "via": "cli"})
        await db.commit()
    return user


async def _main(email: str, revoke: bool) -> int:
    async with AsyncSessionLocal() as db:
        user = await set_admin(db, email, is_admin=not revoke)
    if user is None:
        print(f"No account registered for {email}; sign up first, then re-run.", file=sys.stderr)
        return 1
    print(f"{user.email}: is_admin={user.is_admin}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("email")
    parser.add_argument("--revoke", action="store_true", help="Remove admin instead of granting it")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_main(args.email, args.revoke)))
