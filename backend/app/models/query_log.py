import uuid
from datetime import UTC, datetime

from sqlalchemy import Index
from sqlmodel import Column, DateTime, Field, SQLModel


class QueryLog(SQLModel, table=True):
    __tablename__ = "query_logs"
    __table_args__ = (Index("ix_query_logs_chatbot_created", "chatbot_id", "created_at"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )
    chatbot_id: uuid.UUID | None = Field(default=None, foreign_key="chatbots.id", ondelete="SET NULL", index=True)
    user_id: uuid.UUID | None = Field(default=None, foreign_key="users.id", ondelete="SET NULL", index=True)
    channel: str = Field(default="web", nullable=False)  # 'web' | 'api'
    mode: str = Field(default="standard", nullable=False)  # 'standard' | 'agentic'
    status: str = Field(default="ok", nullable=False, index=True)
    latency_ms: float = Field(default=0.0, nullable=False)
    model: str | None = Field(default=None)
    provider: str | None = Field(default=None)  # 'groq' | 'nim'
    fallback_used: bool = Field(default=False, nullable=False)
    prompt_tokens: int = Field(default=0, nullable=False)
    completion_tokens: int = Field(default=0, nullable=False)
    retrieved_chunks: int = Field(default=0, nullable=False)
    guardrail_reason: str | None = Field(default=None)
    error: str | None = Field(default=None)
