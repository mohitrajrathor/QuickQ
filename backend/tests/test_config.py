import pytest
from pydantic import ValidationError

from app.core.config import DEFAULT_SECRET_KEY, Settings, settings


def test_settings_defaults():
    defaults = {name: field.default for name, field in Settings.model_fields.items()}
    assert defaults["PROJECT_NAME"] == "QuickQ"
    assert defaults["GROQ_PRIMARY_MODEL"] == "openai/gpt-oss-120b"
    assert defaults["GROQ_FALLBACK_MODEL"] == "openai/gpt-oss-20b"
    assert defaults["ENVIRONMENT"] == "development"
    assert settings.CHUNK_SIZE == 512
    assert settings.CHUNK_OVERLAP == 50
    assert settings.MAX_UPLOAD_MB > 0
    assert defaults["NIM_MODEL"] == "qwen/qwen4-35b-a3b"
    assert defaults["NIM_TIMEOUT_SECONDS"] == 60.0


@pytest.mark.parametrize("env_name", ["NIM_API_KEY", "NVIDIA_NIM_KEY"])
def test_nim_key_accepts_both_env_names(monkeypatch, env_name):
    monkeypatch.delenv("NIM_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_NIM_KEY", raising=False)
    monkeypatch.setenv(env_name, "nvapi-test-not-a-real-key")
    assert Settings(_env_file=None).NIM_API_KEY == "nvapi-test-not-a-real-key"


def test_csv_env_lists_are_parsed(monkeypatch):
    monkeypatch.setenv("BACKEND_CORS_ORIGINS", "https://quickq.vercel.app/, http://localhost:5173")
    monkeypatch.setenv("FRONTEND_URL", "https://app.quickq.dev")
    loaded = Settings(_env_file=None)
    assert loaded.BACKEND_CORS_ORIGINS == ["https://quickq.vercel.app", "http://localhost:5173"]
    assert "https://app.quickq.dev" in loaded.cors_origins


def test_production_refuses_default_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", DEFAULT_SECRET_KEY)
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None)


def test_production_refuses_short_secret_and_debug(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "short")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.setenv("DEBUG", "true")
    with pytest.raises(ValidationError, match="DEBUG"):
        Settings(_env_file=None)


def test_production_docs_toggle(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.setenv("DEBUG", "false")
    assert Settings(_env_file=None).docs_enabled is False
    monkeypatch.setenv("DOCS_ENABLED", "true")
    assert Settings(_env_file=None).docs_enabled is True
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("DOCS_ENABLED")
    assert Settings(_env_file=None).docs_enabled is True
