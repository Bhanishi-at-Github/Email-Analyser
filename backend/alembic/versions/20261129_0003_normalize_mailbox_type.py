"""Normalize legacy mailbox_type values that conflated provider with type.

Revision ID: 20261129_0003
Revises: 20261129_0002
Create Date: 2026-11-29 00:00:00

mailbox_type is ownership shape (shared|user), not email provider.
Some seed rows incorrectly stored 'zoho'.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "20261129_0003"
down_revision: Union[str, None] = "20261129_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE mailboxes
        SET mailbox_type = 'user'
        WHERE mailbox_type NOT IN ('shared', 'user')
        """
    )


def downgrade() -> None:
    # Irreversible data normalization.
    pass
