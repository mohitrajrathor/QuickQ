from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_HISTORY_TURNS = 10


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    mode: Literal["standard", "agentic"] | None = None
    history: list[ChatTurn] = Field(default_factory=list)
    stream: bool = False

    @model_validator(mode="before")
    @classmethod
    def accept_query_alias(cls, data: Any) -> Any:
        if isinstance(data, dict) and "query" in data and not data.get("message"):
            data = {**data, "message": data["query"]}
        return data

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be blank")
        return value.strip()

    @field_validator("history")
    @classmethod
    def limit_history(cls, value: list[ChatTurn]) -> list[ChatTurn]:
        # One turn = a user message plus the assistant reply.
        return value[-MAX_HISTORY_TURNS * 2:]

    @property
    def query(self) -> str:
        return self.message


# Alias for backward compatibility
ChatQueryRequest = ChatRequest


class ChatSource(BaseModel):
    id: str | None = None
    content: str = ""
    source: str
    page: int | None = None
    score: float | None = None

    model_config = ConfigDict(from_attributes=True)


class ChatStep(BaseModel):
    type: Literal["plan", "search", "rewrite", "reflect", "answer"]
    detail: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[ChatSource] = Field(default_factory=list)
    mode: Literal["standard", "agentic"] = "standard"
    model: str | None = None
    provider: Literal["groq", "nim"] | None = None
    fallback_used: bool = False
    latency_ms: float = 0.0
    steps: list[ChatStep] = Field(default_factory=list)
    blocked: bool = False

    @field_validator("sources", mode="before")
    @classmethod
    def accept_plain_source_names(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        return [{"source": item} if isinstance(item, str) else item for item in value]

    model_config = ConfigDict(from_attributes=True)


class ChatbotPublicInfo(BaseModel):
    id: str
    name: str
    access_type: str
    agentic_enabled: bool
    default_mode: Literal["standard", "agentic"] = "standard"
    welcome_message: str
