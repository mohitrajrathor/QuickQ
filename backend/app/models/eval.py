import uuid
from datetime import UTC, datetime

from sqlmodel import JSON, Column, DateTime, Field, SQLModel


class EvalRun(SQLModel, table=True):
    __tablename__ = "eval_runs"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    chatbot_id: uuid.UUID = Field(foreign_key="chatbots.id", index=True, nullable=False)
    status: str = Field(default="pending", nullable=False)  # 'pending' | 'running' | 'complete' | 'failed'
    mode: str = Field(default="standard", nullable=False)  # 'standard' | 'agentic'
    judge_model: str | None = Field(default=None)
    ragas_version: str | None = Field(default=None)
    error_message: str | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    completed_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class EvalResult(SQLModel, table=True):
    __tablename__ = "eval_results"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    eval_run_id: uuid.UUID = Field(foreign_key="eval_runs.id", index=True, nullable=False)
    question: str = Field(nullable=False)
    ground_truth: str = Field(nullable=False)
    generated_answer: str | None = Field(default=None)
    faithfulness: float | None = Field(default=None)
    answer_relevancy: float | None = Field(default=None)
    context_recall: float | None = Field(default=None)
    context_precision: float | None = Field(default=None)
    retrieved_contexts: list[str] | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    error: str | None = Field(default=None)
