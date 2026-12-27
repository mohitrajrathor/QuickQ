import uuid
from datetime import UTC, datetime

from sqlmodel import JSON, Column, DateTime, Field, SQLModel


class AuditLog(SQLModel, table=True):
    __tablename__ = "audit_logs"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )
    actor_id: uuid.UUID | None = Field(default=None, foreign_key="users.id", ondelete="SET NULL")
    actor_email: str = Field(nullable=False)
    action: str = Field(nullable=False)  # e.g. 'settings.update', 'user.update', 'chatbot.update'
    target: str = Field(nullable=False)
    details: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
