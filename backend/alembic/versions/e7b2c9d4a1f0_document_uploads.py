"""Store uploaded file bytes in document_uploads instead of passing them through Celery

Revision ID: e7b2c9d4a1f0
Revises: d4e1a2b3c5f6
Create Date: 2026-12-28 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e7b2c9d4a1f0"
down_revision: Union[str, Sequence[str], None] = "d4e1a2b3c5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "document_uploads",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("document_id"),
    )


def downgrade() -> None:
    op.drop_table("document_uploads")
