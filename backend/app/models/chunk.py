import uuid
from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Index
from sqlmodel import Column, DateTime, Field, SQLModel


class Chunk(SQLModel, table=True):
    __tablename__ = "chunks"
    # The full-text column `content_tsv` (generated, GIN-indexed) is created by migration only;
    # it is intentionally not mapped so ORM selects stay lean.
    __table_args__ = (
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, index=True)
    chatbot_id: uuid.UUID = Field(foreign_key="chatbots.id", index=True, nullable=False)
    document_id: uuid.UUID = Field(foreign_key="documents.id", index=True, nullable=False)
    chunk_index: int = Field(nullable=False)
    content: str = Field(nullable=False)
    embedding: list[float] = Field(sa_column=Column(Vector(384), nullable=False))
    source: str = Field(nullable=False)
    page: int | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
