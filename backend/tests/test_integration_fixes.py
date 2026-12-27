"""Cross-module wiring added during integration: page-aware ingestion, document counts, public info."""

import io
import uuid

import pytest
from sqlmodel import select

from app.models.chunk import Chunk
from app.tasks import ingest_task
from tests.conftest import register, unique_email


def test_chunk_pages_keeps_page_numbers(monkeypatch):
    monkeypatch.setattr(ingest_task, "chunk_text", lambda text: [part for part in text.split("|") if part])
    chunks, pages = ingest_task._chunk_pages([(1, "a|b"), (2, "c"), (None, "")])
    assert chunks == ["a", "b", "c"]
    assert pages == [1, 1, 2]


class _FakeEmbedder:
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.01] * 384 for _ in texts]


@pytest.mark.db
async def test_reingestion_replaces_chunks_and_list_reports_document_count(client, db_session, monkeypatch):
    monkeypatch.setattr(ingest_task, "get_embedder", lambda: _FakeEmbedder())
    headers = await register(client, unique_email("integ"))
    cb_id = (await client.post("/api/v1/chatbots", headers=headers, json={"name": "Integ Bot"})).json()["id"]

    content = b"First paragraph about uploads.\n\nSecond paragraph about limits."
    upload = await client.post(
        f"/api/v1/chatbots/{cb_id}/documents", headers=headers,
        files={"file": ("notes.md", io.BytesIO(content), "text/markdown")},
    )
    assert upload.status_code == 201
    doc_id = upload.json()["id"]

    await ingest_task._process_ingestion(uuid.UUID(doc_id), content)
    await ingest_task._process_ingestion(uuid.UUID(doc_id), content)  # retry must not duplicate chunks

    rows = (await db_session.execute(select(Chunk).where(Chunk.document_id == uuid.UUID(doc_id)))).scalars().all()
    assert rows and len({row.chunk_index for row in rows}) == len(rows)

    doc = (await client.get(f"/api/v1/chatbots/{cb_id}/documents/{doc_id}", headers=headers)).json()
    assert doc["status"] == "ready"

    listed = (await client.get("/api/v1/chatbots", headers=headers)).json()
    assert [bot["document_count"] for bot in listed if bot["id"] == cb_id] == [1]


@pytest.mark.db
async def test_empty_document_fails_with_readable_error(client, monkeypatch):
    monkeypatch.setattr(ingest_task, "get_embedder", lambda: _FakeEmbedder())
    headers = await register(client, unique_email("integ_empty"))
    cb_id = (await client.post("/api/v1/chatbots", headers=headers, json={"name": "Empty Bot"})).json()["id"]
    upload = await client.post(
        f"/api/v1/chatbots/{cb_id}/documents", headers=headers,
        files={"file": ("blank.txt", io.BytesIO(b"   \n  "), "text/plain")},
    )
    if upload.status_code != 201:
        pytest.skip("upload validation rejects blank files before ingestion")
    await ingest_task._process_ingestion(uuid.UUID(upload.json()["id"]), b"   \n  ")
    doc = (await client.get(f"/api/v1/chatbots/{cb_id}/documents/{upload.json()['id']}", headers=headers)).json()
    assert doc["status"] == "failed"
    assert "No extractable text" in doc["error_message"]


@pytest.mark.db
async def test_public_info_exposes_default_mode(client):
    headers = await register(client, unique_email("integ_info"))
    cb_id = (await client.post("/api/v1/chatbots", headers=headers, json={"name": "Info Bot"})).json()["id"]
    info = (await client.get(f"/api/v1/chat/web/{cb_id}/info")).json()
    assert info["default_mode"] in ("standard", "agentic")
    assert info["agentic_enabled"] in (True, False)
