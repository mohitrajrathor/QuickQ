"""Admin audit trail (audit_logs)."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.user import User


def add_audit_log(db: AsyncSession, *, actor: User, action: str, target: str, details: dict) -> None:
    """Stage an audit row in the caller's session; it commits with the audited change."""
    db.add(
        AuditLog(
            actor_id=actor.id,
            actor_email=actor.email,
            action=action,
            target=target,
            details=details,
        )
    )
