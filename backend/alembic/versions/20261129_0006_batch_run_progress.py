"""Add durable batch progress and provider metadata columns.

Revision ID: 20261129_0006
Revises: 20261129_0005
Create Date: 2026-11-29 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261129_0006"
down_revision: Union[str, None] = "20261129_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "ai_batch_runs",
        sa.Column(
            "request_options",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "ai_batch_runs",
        sa.Column(
            "target_email_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "ai_batch_runs",
        sa.Column(
            "completed_email_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "ai_batch_runs",
        sa.Column(
            "skipped_email_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "ai_batch_runs",
        sa.Column("model_provider", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "ai_batch_runs",
        sa.Column("model_name", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "ai_batch_runs",
        sa.Column("prompt_version", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "ai_batch_runs",
        sa.Column(
            "threads_processed_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "ai_batch_runs",
        sa.Column(
            "threads_failed_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )

    op.alter_column("ai_batch_runs", "request_options", server_default=None)
    op.alter_column("ai_batch_runs", "target_email_ids", server_default=None)
    op.alter_column("ai_batch_runs", "completed_email_ids", server_default=None)
    op.alter_column("ai_batch_runs", "skipped_email_ids", server_default=None)
    op.alter_column("ai_batch_runs", "threads_processed_count", server_default=None)
    op.alter_column("ai_batch_runs", "threads_failed_count", server_default=None)


def downgrade() -> None:
    op.drop_column("ai_batch_runs", "threads_failed_count")
    op.drop_column("ai_batch_runs", "threads_processed_count")
    op.drop_column("ai_batch_runs", "prompt_version")
    op.drop_column("ai_batch_runs", "model_name")
    op.drop_column("ai_batch_runs", "model_provider")
    op.drop_column("ai_batch_runs", "skipped_email_ids")
    op.drop_column("ai_batch_runs", "completed_email_ids")
    op.drop_column("ai_batch_runs", "target_email_ids")
    op.drop_column("ai_batch_runs", "request_options")
