"""Initial schema for Phase 1 expanded data model.

Revision ID: 20251128_0001
Revises:
Create Date: 2025-11-28 00:00:00
"""

from typing import Sequence, Union

from alembic import op

revision: str = "20251128_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Bootstrap from SQLAlchemy metadata (initial revision only).
    from app.db.base import Base
    import app.models  # noqa: F401

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    from app.db.base import Base
    import app.models  # noqa: F401

    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
