"""Mailbox model for connected company IMAP mailboxes."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base
from app.models.enums import MailboxType, sa_enum
from app.models.mixins import TimestampMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.email import Email
    from app.models.email_conversation import EmailConversation
    from app.models.mailbox_sync_state import MailboxSyncState
    from app.models.organization import Organization


class Mailbox(UUIDPrimaryKeyMixin, TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "mailboxes"

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mailbox_address: Mapped[str] = mapped_column(String(320), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mailbox_type: Mapped[MailboxType] = mapped_column(
        sa_enum(MailboxType, "mailbox_type", 32),
        nullable=False,
        default=MailboxType.SHARED,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    organization: Mapped[Organization] = relationship(back_populates="mailboxes")
    conversations: Mapped[list[EmailConversation]] = relationship(
        back_populates="mailbox"
    )
    emails: Mapped[list[Email]] = relationship(back_populates="mailbox")
    sync_states: Mapped[list[MailboxSyncState]] = relationship(
        back_populates="mailbox",
        cascade="all, delete-orphan",
    )
