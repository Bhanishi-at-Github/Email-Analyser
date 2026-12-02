"""Normalized email recipient rows (to/cc/bcc)."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base
from app.models.enums import RecipientType, sa_enum
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.email import Email


class EmailRecipient(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "email_recipients"
    __table_args__ = (
        UniqueConstraint(
            "email_id",
            "recipient_type",
            "address",
            name="uq_email_recipients_email_type_address",
        ),
    )

    email_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("emails.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recipient_type: Mapped[RecipientType] = mapped_column(
        sa_enum(RecipientType, "recipient_type", 16),
        nullable=False,
    )
    address: Mapped[str] = mapped_column(String(320), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    email: Mapped[Email] = relationship(back_populates="recipients")
