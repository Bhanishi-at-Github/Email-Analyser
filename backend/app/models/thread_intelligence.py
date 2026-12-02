"""Thread-level AI intelligence for a full email conversation."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, Uuid

from app.db.base import Base
from app.models.enums import ConversationStatus, EmailCategory, sa_enum
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.email_conversation import EmailConversation
    from app.models.organization import Organization

JSONType = JSON().with_variant(JSONB(), "postgresql")


class ThreadIntelligence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "thread_intelligence"
    __table_args__ = (
        Index("ix_thread_intelligence_conversation_id", "conversation_id"),
        Index(
            "ix_thread_intelligence_conversation_current",
            "conversation_id",
            "is_current",
        ),
        Index("ix_thread_intelligence_organization_id", "organization_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("email_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    model_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    overall_summary: Mapped[str] = mapped_column(Text, nullable=False)
    primary_issue: Mapped[str | None] = mapped_column(Text, nullable=True)
    conversation_status: Mapped[ConversationStatus] = mapped_column(
        sa_enum(ConversationStatus, "conversation_status", 64),
        nullable=False,
    )
    primary_category: Mapped[EmailCategory | None] = mapped_column(
        sa_enum(EmailCategory, "thread_primary_category", 64),
        nullable=True,
    )
    latest_client_request: Mapped[str | None] = mapped_column(Text, nullable=True)
    latest_internal_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_waiting: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    issue_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pending_actions: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    outstanding_commitments: Mapped[list[str]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    follow_up_requirements: Mapped[list[str]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    latest_deadline_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    latest_deadline_source_text: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
    )
    evidence: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    requires_human_review: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )
    raw_output: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    organization: Mapped[Organization] = relationship()
    conversation: Mapped[EmailConversation] = relationship(
        back_populates="intelligence_results"
    )
