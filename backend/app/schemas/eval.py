import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EvalMode = Literal["standard", "agentic"]


class EvalRunResponse(BaseModel):
    id: uuid.UUID
    chatbot_id: uuid.UUID
    status: str  # pending | running | complete | failed
    created_at: datetime
    completed_at: datetime | None = None
    mode: EvalMode = "standard"
    judge_model: str | None = None
    ragas_version: str | None = None
    error_message: str | None = None

    model_config = ConfigDict(from_attributes=True)


class EvalResultResponse(BaseModel):
    id: uuid.UUID
    eval_run_id: uuid.UUID
    question: str
    ground_truth: str
    generated_answer: str | None = None
    faithfulness: float | None = None
    answer_relevancy: float | None = None
    context_recall: float | None = None
    context_precision: float | None = None
    retrieved_contexts: list[str] | None = None
    error: str | None = None

    model_config = ConfigDict(from_attributes=True)


class EvalRunDetailResponse(EvalRunResponse):
    total_questions: int = 0
    scored_questions: int = 0
    average_faithfulness: float | None = None
    average_answer_relevancy: float | None = None
    average_context_recall: float | None = None
    average_context_precision: float | None = None
    results: list[EvalResultResponse] = Field(default_factory=list)
