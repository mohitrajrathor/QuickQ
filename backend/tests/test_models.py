import uuid

from app.models import APIKey, AuditLog, Chatbot, Chunk, Document, EvalResult, EvalRun, QueryLog, User
from app.models.platform_setting import PlatformSettingRow


def test_user_model_defaults():
    user = User(email="test@example.com", password_hash="hashed_pw")
    assert isinstance(user.id, uuid.UUID)
    assert user.storage_used_bytes == 0
    assert user.is_active is True
    assert user.is_admin is False


def test_chatbot_model_defaults():
    user_id = uuid.uuid4()
    chatbot = Chatbot(user_id=user_id, name="Test Bot", instructions="Be helpful.")
    assert chatbot.user_id == user_id
    assert chatbot.access_type == "public"
    assert chatbot.allowed_emails == []
    assert chatbot.welcome_message is None


def test_document_and_api_key_defaults():
    doc = Document(chatbot_id=uuid.uuid4(), filename="doc.pdf", file_type="pdf", size_bytes=1024)
    assert doc.status == "pending"
    key = APIKey(chatbot_id=uuid.uuid4(), user_id=uuid.uuid4(), key_name="default", key_hash="h")
    assert key.is_active is True
    assert key.key_prefix is None


def test_eval_models():
    eval_run = EvalRun(chatbot_id=uuid.uuid4())
    assert eval_run.status == "pending"
    result = EvalResult(eval_run_id=eval_run.id, question="What is RAG?", ground_truth="Retrieval Augmented Generation")
    assert result.faithfulness is None


def test_chunk_model_has_page_and_hnsw_index():
    chunk = Chunk(
        chatbot_id=uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=0,
        content="Sample text", embedding=[0.1] * 384, source="doc.pdf", page=3,
    )
    assert chunk.page == 3
    index_names = {index.name for index in Chunk.__table__.indexes}
    assert "ix_chunks_embedding_hnsw" in index_names


def test_observability_models():
    log = QueryLog(chatbot_id=uuid.uuid4(), channel="api", mode="agentic", status="ok", latency_ms=12.5)
    assert log.fallback_used is False
    assert log.prompt_tokens == 0
    audit = AuditLog(actor_email="a@b.com", action="settings.update", target="platform_settings", details={})
    assert isinstance(audit.id, uuid.UUID)
    assert PlatformSettingRow().id == 1
