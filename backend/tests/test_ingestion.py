import os
import uuid

import pytest

from app.core.config import settings
from app.models.chunk import Chunk
from app.services.ingestion import embedder as embedder_module
from app.services.ingestion.chunker import chunk_text
from app.services.ingestion.extractor import extract_txt
from app.services.ingestion.vector_store import upsert_chunks


def test_txt_extractor():
    sample_bytes = b"Hello world! This is a test document."
    assert extract_txt(sample_bytes) == "Hello world! This is a test document."


def test_chunker_splitting():
    chunks = chunk_text("Sentence one. " * 100, chunk_size=200, chunk_overlap=20)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)
    assert all(c == c.strip() and c for c in chunks)


def test_chunker_allows_zero_overlap():
    chunks = chunk_text("word " * 200, chunk_size=100, chunk_overlap=0)
    assert sum(len(c) for c in chunks) <= len("word " * 200)


def test_embed_query_uses_bge_instruction(monkeypatch):
    seen = {}

    class FakeModel:
        def encode(self, value, **kwargs):
            seen["value"], seen["kwargs"] = value, kwargs
            import numpy as np
            return np.zeros(384) if isinstance(value, str) else np.zeros((len(value), 384))

    model = embedder_module.EmbeddingModel.__new__(embedder_module.EmbeddingModel)
    model.model = FakeModel()
    assert len(model.embed_query("pricing")) == 384
    assert seen["value"] == settings.EMBEDDING_QUERY_INSTRUCTION + "pricing"
    assert seen["kwargs"]["normalize_embeddings"] is True
    model.embed_texts(["passage"])
    assert seen["value"] == ["passage"]  # passages are embedded without the instruction
    assert model.embed_texts([]) == []


async def test_upsert_chunks_sets_index_and_page():
    class Session:
        added: list = []

        def add_all(self, items):
            self.added = list(items)

        async def commit(self):
            self.committed = True

    session = Session()
    chatbot_id, document_id = uuid.uuid4(), uuid.uuid4()
    await upsert_chunks(session, ["a", "b"], [[0.0] * 384] * 2, chatbot_id, document_id, "f.pdf", pages=[1, 2])
    assert [(c.chunk_index, c.page, c.source) for c in session.added] == [(0, 1, "f.pdf"), (1, 2, "f.pdf")]
    assert all(isinstance(c, Chunk) and c.chatbot_id == chatbot_id for c in session.added)


@pytest.mark.skipif(os.getenv("RUN_MODEL_TESTS") != "1", reason="set RUN_MODEL_TESTS=1 to load bge-small locally")
def test_real_embedder_dimensions():
    vectors = embedder_module.get_embedder().embed_texts(["Sample text 1", "Sample text 2"])
    assert len(vectors) == 2 and len(vectors[0]) == 384
