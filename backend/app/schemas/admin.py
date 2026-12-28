import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

KpiRange = Literal["24h", "7d", "30d"]


class KpiTotals(BaseModel):
    users: int
    active_users: int
    chatbots: int
    documents: int
    chunks: int
    queries: int


class KpiWindow(BaseModel):
    queries: int
    unique_users: int
    avg_latency_ms: float | None
    p50_latency_ms: float | None
    p95_latency_ms: float | None
    error_rate: float
    guardrail_blocks: int
    fallback_rate: float
    rate_limited: int
    prompt_tokens: int
    completion_tokens: int
    est_cost_usd: float


class KpiBucket(BaseModel):
    bucket: datetime
    queries: int
    errors: int
    blocked: int
    p95_latency_ms: float | None


class TopChatbot(BaseModel):
    id: uuid.UUID
    name: str
    queries: int


class LatestEval(BaseModel):
    chatbot_id: uuid.UUID
    chatbot_name: str
    faithfulness: float | None
    answer_relevancy: float | None
    context_precision: float | None
    context_recall: float | None
    created_at: datetime


class KpiResponse(BaseModel):
    range: KpiRange
    totals: KpiTotals
    window: KpiWindow
    timeseries: list[KpiBucket]
    by_mode: dict[str, int]
    by_channel: dict[str, int]
    by_provider: dict[str, int]
    top_chatbots: list[TopChatbot]
    latest_eval: LatestEval | None


class AdminUserItem(BaseModel):
    id: uuid.UUID
    email: str
    is_active: bool
    is_admin: bool
    created_at: datetime
    chatbots: int
    queries: int


class AdminUserList(BaseModel):
    items: list[AdminUserItem]
    total: int


class AdminUserUpdate(BaseModel):
    is_active: bool | None = None
    is_admin: bool | None = None


class AdminChatbotItem(BaseModel):
    id: uuid.UUID
    name: str
    owner_email: str
    is_active: bool
    access_type: str
    documents: int
    queries: int
    created_at: datetime


class AdminChatbotList(BaseModel):
    items: list[AdminChatbotItem]
    total: int


class AdminChatbotUpdate(BaseModel):
    is_active: bool


class QueryLogItem(BaseModel):
    id: uuid.UUID
    created_at: datetime
    chatbot_name: str | None
    channel: str
    mode: str
    status: str
    latency_ms: float
    model: str | None
    provider: str | None = None
    fallback_used: bool
    guardrail_reason: str | None


class QueryLogList(BaseModel):
    items: list[QueryLogItem]
    total: int


class AuditLogItem(BaseModel):
    id: uuid.UUID
    created_at: datetime
    actor_email: str
    action: str
    target: str
    details: dict


class AuditLogList(BaseModel):
    items: list[AuditLogItem]
    total: int


ComponentStatus = Literal["ok", "error"]


class SystemStatus(BaseModel):
    db: ComponentStatus
    redis: ComponentStatus
    worker: Literal["ok", "error", "unknown"]
    llm: Literal["ok", "error", "unconfigured"]
    nim: Literal["ok", "error", "unconfigured"]
    version: str
    environment: str
