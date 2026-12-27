import uuid

from sqlalchemy import Column, ForeignKey, LargeBinary, Uuid
from sqlmodel import Field, SQLModel


class DocumentUpload(SQLModel, table=True):
    """Raw bytes of an uploaded file, kept until ingestion succeeds.

    Lets the ingestion task receive only the document id, so tenant content never travels
    through the Celery broker or shows up in worker logs.
    """

    __tablename__ = "document_uploads"

    document_id: uuid.UUID = Field(
        sa_column=Column(Uuid, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    )
    content: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
