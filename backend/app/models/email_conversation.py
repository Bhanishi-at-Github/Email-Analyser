"""Email conversation (thread) scoped to a mailbox."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base
from app.models.mixins import TimestampMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.ai_action_item import AiActionItem
    from app.models.email import Email
    from app.models.mailbox import Mailbox
    from app.models.thread_intelligence import ThreadIntelligence


class EmailConversation(UUIDPrimaryKeyMixin, TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "email_conversations"
    __table_args__ = (
        UniqueConstraint(
            "mailbox_id",
            "external_conversation_id",
            name="uq_conversations_mailbox_external_id",
        ),
    )

    mailbox_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mailboxes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    external_conversation_id: Mapped[str] = mapped_column(String(512), nullable=False)
    subject_normalized: Mapped[str | None] = mapped_column(String(998), nullable=True)
    latest_email_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    mailbox: Mapped[Mailbox] = relationship(back_populates="conversations")
    emails: Mapped[list[Email]] = relationship(back_populates="conversation")
    intelligence_results: Mapped[list[ThreadIntelligence]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
    )
    ai_action_items: Mapped[list[AiActionItem]] = relationship(
        back_populates="conversation"
    )
