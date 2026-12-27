"""Eval run metadata (mode, judge model, ragas version, errors) and per-row contexts

Revision ID: d4e1a2b3c5f6
Revises: c75426f889ed
Create Date: 2026-12-27 23:30:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = "d4e1a2b3c5f6"
down_revision: Union[str, Sequence[str], None] = "c75426f889ed"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "eval_runs",
        sa.Column("mode", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default="standard"),
    )
    op.add_column("eval_runs", sa.Column("judge_model", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
    op.add_column("eval_runs", sa.Column("ragas_version", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
    op.add_column("eval_runs", sa.Column("error_message", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
    op.add_column("eval_results", sa.Column("retrieved_contexts", sa.JSON(), nullable=True))
    op.add_column("eval_results", sa.Column("error", sqlmodel.sql.sqltypes.AutoString(), nullable=True))


def downgrade() -> None:
    op.drop_column("eval_results", "error")
    op.drop_column("eval_results", "retrieved_contexts")
    op.drop_column("eval_runs", "error_message")
    op.drop_column("eval_runs", "ragas_version")
    op.drop_column("eval_runs", "judge_model")
    op.drop_column("eval_runs", "mode")
