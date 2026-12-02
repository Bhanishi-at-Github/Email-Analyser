"""Action items extracted from emails/threads by the AI engine."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base
from app.models.enums import ActionItemOrigin, ActionItemStatus, Priority, sa_enum
from app.models.mixins import TimestampMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.email import Email
    from app.models.email_conversation import EmailConversation
    from app.models.organization import Organization


class AiActionItem(UUIDPrimaryKeyMixin, TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "ai_action_items"
    __table_args__ = (
        Index("ix_ai_action_items_organization_id", "organization_id"),
        Index("ix_ai_action_items_email_id", "email_id"),
        Index("ix_ai_action_items_conversation_id", "conversation_id"),
        Index("ix_ai_action_items_status", "status"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    email_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("emails.id", ondelete="SET NULL"),
        nullable=True,
    )
    conversation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("email_conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_owner: Mapped[str | None] = mapped_column(String(255), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    priority: Mapped[Priority] = mapped_column(
        sa_enum(Priority, "action_item_priority", 32),
        nullable=False,
        default=Priority.MEDIUM,
    )
    status: Mapped[ActionItemStatus] = mapped_column(
        sa_enum(ActionItemStatus, "action_item_status", 32),
        nullable=False,
        default=ActionItemStatus.OPEN,
    )
    origin: Mapped[ActionItemOrigin] = mapped_column(
        sa_enum(ActionItemOrigin, "action_item_origin", 32),
        nullable=False,
        default=ActionItemOrigin.AI_SUGGESTION,
    )
    client_facing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    follow_up_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    model_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    organization: Mapped[Organization] = relationship()
    email: Mapped[Email | None] = relationship(back_populates="ai_action_items")
    conversation: Mapped[EmailConversation | None] = relationship(
        back_populates="ai_action_items"
    )
