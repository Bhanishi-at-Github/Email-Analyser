"""AI processing job tracking for emails, threads, and batches."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, Uuid

from app.db.base import Base
from app.models.enums import AiJobStatus, AiJobType, sa_enum
from app.models.mixins import TimestampMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.email import Email
    from app.models.email_conversation import EmailConversation
    from app.models.organization import Organization

JSONType = JSON().with_variant(JSONB(), "postgresql")


class AiBatchRun(UUIDPrimaryKeyMixin, TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "ai_batch_runs"
    __table_args__ = (Index("ix_ai_batch_runs_organization_id", "organization_id"),)

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[AiJobStatus] = mapped_column(
        sa_enum(AiJobStatus, "ai_batch_status", 32),
        nullable=False,
        default=AiJobStatus.PENDING,
    )
    force_reprocess: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pending_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processing_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    threads_processed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    threads_failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failure_summary: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    request_options: Mapped[dict[str, Any]] = mapped_column(
        JSONType,
        nullable=False,
        default=dict,
    )
    target_email_ids: Mapped[list[str]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    completed_email_ids: Mapped[list[str]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    skipped_email_ids: Mapped[list[str]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    model_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    organization: Mapped[Organization] = relationship()
    jobs: Mapped[list[AiProcessingJob]] = relationship(
        back_populates="batch_run",
        cascade="all, delete-orphan",
    )


class AiProcessingJob(UUIDPrimaryKeyMixin, TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "ai_processing_jobs"
    __table_args__ = (
        Index("ix_ai_processing_jobs_organization_id", "organization_id"),
        Index("ix_ai_processing_jobs_email_id", "email_id"),
        Index("ix_ai_processing_jobs_batch_id", "batch_id"),
        Index("ix_ai_processing_jobs_status", "status"),
        Index(
            "ix_ai_processing_jobs_email_type_status",
            "email_id",
            "job_type",
            "status",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    email_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("emails.id", ondelete="CASCADE"),
        nullable=True,
    )
    conversation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("email_conversations.id", ondelete="CASCADE"),
        nullable=True,
    )
    batch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ai_batch_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_type: Mapped[AiJobType] = mapped_column(
        sa_enum(AiJobType, "ai_job_type", 64),
        nullable=False,
    )
    status: Mapped[AiJobStatus] = mapped_column(
        sa_enum(AiJobStatus, "ai_job_status", 32),
        nullable=False,
        default=AiJobStatus.PENDING,
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    organization: Mapped[Organization] = relationship()
    email: Mapped[Email | None] = relationship(back_populates="ai_jobs")
    conversation: Mapped[EmailConversation | None] = relationship()
    batch_run: Mapped[AiBatchRun | None] = relationship(back_populates="jobs")
