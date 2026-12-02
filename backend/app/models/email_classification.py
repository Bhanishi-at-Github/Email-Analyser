"""AI classification result for an email. Original AI rows are retained."""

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
from app.models.enums import EmailCategory, Priority, Sentiment, sa_enum
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.email import Email

JSONType = JSON().with_variant(JSONB(), "postgresql")


class EmailClassification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "email_classifications"
    __table_args__ = (
        Index("ix_email_classifications_category_priority", "category", "priority"),
        Index(
            "ix_email_classifications_requires_human_review",
            "requires_human_review",
        ),
        Index("ix_email_classifications_email_id", "email_id"),
        Index(
            "ix_email_classifications_email_current",
            "email_id",
            "is_current",
        ),
    )

    email_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("emails.id", ondelete="CASCADE"),
        nullable=False,
    )
    model_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[EmailCategory] = mapped_column(
        sa_enum(EmailCategory, "email_category", 64),
        nullable=False,
    )
    priority: Mapped[Priority] = mapped_column(
        sa_enum(Priority, "priority", 32),
        nullable=False,
    )
    sentiment: Mapped[Sentiment] = mapped_column(
        sa_enum(Sentiment, "sentiment", 32),
        nullable=False,
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    response_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    action_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    client_waiting: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    follow_up_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deadline_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    commitment_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    commitment_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_points: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    evidence: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    project_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    deadline_source_text: Mapped[str | None] = mapped_column(String(512), nullable=True)
    suggested_actions: Mapped[list[str]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    requires_human_review: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )
    raw_output: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    email: Mapped[Email] = relationship(back_populates="classifications")
