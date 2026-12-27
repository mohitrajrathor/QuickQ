import pytest
from pydantic import ValidationError

from app.schemas.auth import RegisterRequest, UserResponse
from app.schemas.chatbot import ChatbotCreate, ChatbotUpdate
from app.services.platform_settings import PlatformSettings, PlatformSettingsUpdate


def test_register_password_policy():
    assert RegisterRequest(email="user@example.com", password="longenough").email == "user@example.com"
    with pytest.raises(ValidationError):
        RegisterRequest(email="not-an-email", password="longenough")
    with pytest.raises(ValidationError):
        RegisterRequest(email="user@example.com", password="short7!")
    with pytest.raises(ValidationError):
        RegisterRequest(email="user@example.com", password="        ")
    with pytest.raises(ValidationError):
        RegisterRequest(email="user@example.com", password="é" * 40)  # 80 bytes > bcrypt limit


def test_user_response_exposes_admin_flag():
    assert "is_admin" in UserResponse.model_fields


def test_chatbot_schemas_validate():
    cb = ChatbotCreate(name="Support Bot", access_type="restricted", allowed_emails=["a@b.com"])
    assert cb.allowed_emails == ["a@b.com"]
    with pytest.raises(ValidationError):
        ChatbotCreate(name="Bot", access_type="secret")
    with pytest.raises(ValidationError):
        ChatbotCreate(name="")
    with pytest.raises(ValidationError):
        ChatbotUpdate(allowed_emails=["nope"])


def test_platform_settings_contract_and_ranges():
    defaults = PlatformSettings()
    expected = {
        "llm_primary_model", "llm_fallback_model", "fallback_enabled", "rate_limit_per_minute",
        "guardrails_enabled", "toxicity_threshold", "prompt_injection_enabled", "default_rag_mode",
        "agentic_enabled", "agentic_max_steps", "top_k", "hybrid_search_enabled", "rerank_enabled",
        "signups_enabled", "maintenance_mode", "max_documents_per_chatbot",
    }
    assert set(defaults.model_dump()) == expected
    assert defaults.default_rag_mode == "standard"
    for bad in ({"top_k": 0}, {"toxicity_threshold": 1.5}, {"rate_limit_per_minute": 0},
                {"default_rag_mode": "turbo"}, {"llm_primary_model": "bad model; drop"}, {"unknown": 1}):
        with pytest.raises(ValidationError):
            PlatformSettingsUpdate(**bad)
    assert PlatformSettingsUpdate(top_k=8).model_dump(exclude_none=True) == {"top_k": 8}
