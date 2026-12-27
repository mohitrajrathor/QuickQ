import uuid
from datetime import UTC, datetime

from sqlmodel import JSON, Column, DateTime, Field, SQLModel


class Chatbot(SQLModel, table=True):
    __tablename__ = "chatbots"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, nullable=False)
    name: str = Field(nullable=False)
    instructions: str = Field(default="You are a helpful AI assistant.", nullable=False)
    welcome_message: str | None = Field(default=None)
    access_type: str = Field(default="public", nullable=False)  # 'public' | 'restricted'
    allowed_emails: list[str] | None = Field(default=[], sa_column=Column(JSON))
    is_active: bool = Field(default=True, nullable=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
