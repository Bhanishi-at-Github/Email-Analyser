"""Add IMAP sync state and email UID identity columns.

Revision ID: 20261129_0002
Revises: 20251128_0001
Create Date: 2026-11-29 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261129_0002"
down_revision: Union[str, None] = "20251128_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "emails",
        sa.Column("folder_name", sa.String(length=255), nullable=False, server_default="INBOX"),
    )
    op.add_column("emails", sa.Column("uid_validity", sa.BigInteger(), nullable=True))
    op.add_column("emails", sa.Column("external_uid", sa.BigInteger(), nullable=True))
    op.add_column("emails", sa.Column("in_reply_to", sa.String(length=998), nullable=True))
    op.add_column("emails", sa.Column("references_header", sa.Text(), nullable=True))
    op.add_column("emails", sa.Column("body_html", sa.Text(), nullable=True))
    op.add_column(
        "emails",
        sa.Column(
            "attachments_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )

    op.create_index(
        "ix_emails_mailbox_internet_message_id",
        "emails",
        ["mailbox_id", "internet_message_id"],
    )
    op.create_unique_constraint(
        "uq_emails_mailbox_folder_uidvalidity_uid",
        "emails",
        ["mailbox_id", "folder_name", "uid_validity", "external_uid"],
    )

    op.create_table(
        "mailbox_sync_states",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("mailbox_id", sa.Uuid(), nullable=False),
        sa.Column("folder_name", sa.String(length=255), nullable=False),
        sa.Column("uid_validity", sa.BigInteger(), nullable=True),
        sa.Column("sync_mode", sa.String(length=32), nullable=False),
        sa.Column("backfill_start_date", sa.Date(), nullable=True),
        sa.Column("backfill_boundary_uid", sa.BigInteger(), nullable=True),
        sa.Column("last_backfill_uid", sa.BigInteger(), nullable=True),
        sa.Column("last_processed_uid", sa.BigInteger(), nullable=True),
        sa.Column("backfill_completed", sa.Boolean(), nullable=False),
        sa.Column("backfill_total_candidates", sa.BigInteger(), nullable=True),
        sa.Column("backfill_imported_count", sa.BigInteger(), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sync_status", sa.String(length=32), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(["mailbox_id"], ["mailboxes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "mailbox_id",
            "folder_name",
            name="uq_mailbox_sync_states_mailbox_folder",
        ),
    )
    op.create_index(
        "ix_mailbox_sync_states_mailbox_id",
        "mailbox_sync_states",
        ["mailbox_id"],
    )

    op.alter_column("emails", "folder_name", server_default=None)
    op.alter_column("emails", "attachments_metadata", server_default=None)


def downgrade() -> None:
    op.drop_index("ix_mailbox_sync_states_mailbox_id", table_name="mailbox_sync_states")
    op.drop_table("mailbox_sync_states")

    op.drop_constraint(
        "uq_emails_mailbox_folder_uidvalidity_uid",
        "emails",
        type_="unique",
    )
    op.drop_index("ix_emails_mailbox_internet_message_id", table_name="emails")
    op.drop_column("emails", "attachments_metadata")
    op.drop_column("emails", "body_html")
    op.drop_column("emails", "references_header")
    op.drop_column("emails", "in_reply_to")
    op.drop_column("emails", "external_uid")
    op.drop_column("emails", "uid_validity")
    op.drop_column("emails", "folder_name")
