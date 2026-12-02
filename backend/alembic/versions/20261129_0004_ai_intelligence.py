"""Add AI classification intelligence tables and extended fields.

Revision ID: 20261129_0004
Revises: 20261129_0003
Create Date: 2026-11-29 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261129_0004"
down_revision: Union[str, None] = "20261129_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "email_classifications",
        sa.Column("client_waiting", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "email_classifications",
        sa.Column(
            "follow_up_required",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "email_classifications",
        sa.Column(
            "deadline_detected",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "email_classifications",
        sa.Column(
            "commitment_detected",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "email_classifications",
        sa.Column("commitment_description", sa.Text(), nullable=True),
    )
    op.add_column(
        "email_classifications",
        sa.Column(
            "key_points",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "email_classifications",
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "email_classifications",
        sa.Column("explanation", sa.Text(), nullable=True),
    )

    op.create_table(
        "thread_intelligence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("model_provider", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("prompt_version", sa.String(length=64), nullable=False),
        sa.Column("overall_summary", sa.Text(), nullable=False),
        sa.Column("primary_issue", sa.Text(), nullable=True),
        sa.Column("conversation_status", sa.String(length=64), nullable=False),
        sa.Column("primary_category", sa.String(length=64), nullable=True),
        sa.Column("latest_client_request", sa.Text(), nullable=True),
        sa.Column("latest_internal_response", sa.Text(), nullable=True),
        sa.Column("client_waiting", sa.Boolean(), nullable=False),
        sa.Column("issue_resolved", sa.Boolean(), nullable=False),
        sa.Column(
            "pending_actions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "outstanding_commitments",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "follow_up_requirements",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("latest_deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("latest_deadline_source_text", sa.String(length=512), nullable=True),
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=4, scale=3), nullable=False),
        sa.Column("requires_human_review", sa.Boolean(), nullable=False),
        sa.Column("raw_output", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["email_conversations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_thread_intelligence_conversation_id",
        "thread_intelligence",
        ["conversation_id"],
    )
    op.create_index(
        "ix_thread_intelligence_conversation_current",
        "thread_intelligence",
        ["conversation_id", "is_current"],
    )
    op.create_index(
        "ix_thread_intelligence_organization_id",
        "thread_intelligence",
        ["organization_id"],
    )

    op.create_table(
        "ai_batch_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("force_reprocess", sa.Boolean(), nullable=False),
        sa.Column("total_count", sa.Integer(), nullable=False),
        sa.Column("pending_count", sa.Integer(), nullable=False),
        sa.Column("processing_count", sa.Integer(), nullable=False),
        sa.Column("completed_count", sa.Integer(), nullable=False),
        sa.Column("failed_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column(
            "failure_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_batch_runs_organization_id",
        "ai_batch_runs",
        ["organization_id"],
    )

    op.create_table(
        "ai_processing_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("email_id", sa.Uuid(), nullable=True),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("job_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("model_provider", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column("prompt_version", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["ai_batch_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["email_conversations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["email_id"], ["emails.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_processing_jobs_organization_id",
        "ai_processing_jobs",
        ["organization_id"],
    )
    op.create_index("ix_ai_processing_jobs_email_id", "ai_processing_jobs", ["email_id"])
    op.create_index("ix_ai_processing_jobs_batch_id", "ai_processing_jobs", ["batch_id"])
    op.create_index("ix_ai_processing_jobs_status", "ai_processing_jobs", ["status"])
    op.create_index(
        "ix_ai_processing_jobs_email_type_status",
        "ai_processing_jobs",
        ["email_id", "job_type", "status"],
    )

    op.create_table(
        "ai_action_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("email_id", sa.Uuid(), nullable=True),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("assigned_owner", sa.String(length=255), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("priority", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("client_facing", sa.Boolean(), nullable=False),
        sa.Column("follow_up_required", sa.Boolean(), nullable=False),
        sa.Column("model_provider", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("prompt_version", sa.String(length=64), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["email_conversations.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["email_id"], ["emails.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_action_items_organization_id",
        "ai_action_items",
        ["organization_id"],
    )
    op.create_index("ix_ai_action_items_email_id", "ai_action_items", ["email_id"])
    op.create_index(
        "ix_ai_action_items_conversation_id",
        "ai_action_items",
        ["conversation_id"],
    )
    op.create_index("ix_ai_action_items_status", "ai_action_items", ["status"])

    op.alter_column("email_classifications", "client_waiting", server_default=None)
    op.alter_column("email_classifications", "follow_up_required", server_default=None)
    op.alter_column("email_classifications", "deadline_detected", server_default=None)
    op.alter_column("email_classifications", "commitment_detected", server_default=None)
    op.alter_column("email_classifications", "key_points", server_default=None)
    op.alter_column("email_classifications", "evidence", server_default=None)


def downgrade() -> None:
    op.drop_index("ix_ai_action_items_status", table_name="ai_action_items")
    op.drop_index("ix_ai_action_items_conversation_id", table_name="ai_action_items")
    op.drop_index("ix_ai_action_items_email_id", table_name="ai_action_items")
    op.drop_index("ix_ai_action_items_organization_id", table_name="ai_action_items")
    op.drop_table("ai_action_items")

    op.drop_index(
        "ix_ai_processing_jobs_email_type_status",
        table_name="ai_processing_jobs",
    )
    op.drop_index("ix_ai_processing_jobs_status", table_name="ai_processing_jobs")
    op.drop_index("ix_ai_processing_jobs_batch_id", table_name="ai_processing_jobs")
    op.drop_index("ix_ai_processing_jobs_email_id", table_name="ai_processing_jobs")
    op.drop_index(
        "ix_ai_processing_jobs_organization_id",
        table_name="ai_processing_jobs",
    )
    op.drop_table("ai_processing_jobs")

    op.drop_index("ix_ai_batch_runs_organization_id", table_name="ai_batch_runs")
    op.drop_table("ai_batch_runs")

    op.drop_index(
        "ix_thread_intelligence_organization_id",
        table_name="thread_intelligence",
    )
    op.drop_index(
        "ix_thread_intelligence_conversation_current",
        table_name="thread_intelligence",
    )
    op.drop_index(
        "ix_thread_intelligence_conversation_id",
        table_name="thread_intelligence",
    )
    op.drop_table("thread_intelligence")

    op.drop_column("email_classifications", "explanation")
    op.drop_column("email_classifications", "evidence")
    op.drop_column("email_classifications", "key_points")
    op.drop_column("email_classifications", "commitment_description")
    op.drop_column("email_classifications", "commitment_detected")
    op.drop_column("email_classifications", "deadline_detected")
    op.drop_column("email_classifications", "follow_up_required")
    op.drop_column("email_classifications", "client_waiting")
