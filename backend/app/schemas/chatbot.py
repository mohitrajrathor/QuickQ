import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

AccessType = Literal["public", "restricted"]


class ChatbotCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    instructions: str = Field(default="You are a helpful AI assistant.", max_length=4000)
    welcome_message: str | None = Field(default=None, max_length=500)
    access_type: AccessType = "public"
    allowed_emails: list[EmailStr] = Field(default_factory=list, max_length=500)


class ChatbotUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    instructions: str | None = Field(default=None, max_length=4000)
    welcome_message: str | None = Field(default=None, max_length=500)
    access_type: AccessType | None = None
    allowed_emails: list[EmailStr] | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class ChatbotResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    instructions: str
    welcome_message: str | None = None
    access_type: str
    allowed_emails: list[str] = Field(default_factory=list)
    is_active: bool
    created_at: datetime
    document_count: int | None = None  # filled by the list endpoint

    model_config = ConfigDict(from_attributes=True)
