"""Record which LLM provider (groq | nim) served each query

Revision ID: f3a9c1d7b2e4
Revises: e7b2c9d4a1f0
Create Date: 2026-12-28 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = "f3a9c1d7b2e4"
down_revision: Union[str, Sequence[str], None] = "e7b2c9d4a1f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("query_logs", sa.Column("provider", sqlmodel.sql.sqltypes.AutoString(), nullable=True))


def downgrade() -> None:
    op.drop_column("query_logs", "provider")
