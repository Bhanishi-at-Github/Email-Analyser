"""Add action item origin (explicit_request vs ai_suggestion).

Revision ID: 20261129_0005
Revises: 20261129_0004
Create Date: 2026-11-29 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261129_0005"
down_revision: Union[str, None] = "20261129_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "ai_action_items",
        sa.Column(
            "origin",
            sa.String(length=32),
            nullable=False,
            server_default="ai_suggestion",
        ),
    )
    op.alter_column("ai_action_items", "origin", server_default=None)


def downgrade() -> None:
    op.drop_column("ai_action_items", "origin")
