"""Persisted email message with IMAP UID identity for idempotent ingestion."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, Uuid

from app.db.base import Base
from app.models.enums import IngestionStatus, sa_enum
from app.models.mixins import TimestampMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.ai_action_item import AiActionItem
    from app.models.ai_processing_job import AiProcessingJob
    from app.models.classification_correction import ClassificationCorrection
    from app.models.client import Client
    from app.models.email_classification import EmailClassification
    from app.models.email_conversation import EmailConversation
    from app.models.email_recipient import EmailRecipient
    from app.models.mailbox import Mailbox
    from app.models.organization import Organization
    from app.models.project import Project
    from app.models.task import Task

JSONType = JSON().with_variant(JSONB(), "postgresql")


class Email(UUIDPrimaryKeyMixin, TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "emails"
    __table_args__ = (
        UniqueConstraint(
            "mailbox_id",
            "external_message_id",
            name="uq_emails_mailbox_external_message",
        ),
        UniqueConstraint(
            "mailbox_id",
            "folder_name",
            "uid_validity",
            "external_uid",
            name="uq_emails_mailbox_folder_uidvalidity_uid",
        ),
        Index("ix_emails_mailbox_received_at", "mailbox_id", "received_at"),
        Index(
            "ix_emails_organization_ingestion_status",
            "organization_id",
            "ingestion_status",
        ),
        Index("ix_emails_conversation_id", "conversation_id"),
        Index("ix_emails_mailbox_internet_message_id", "mailbox_id", "internet_message_id"),
        Index(
            "uq_emails_mailbox_graph_message",
            "mailbox_id",
            "graph_message_id",
            unique=True,
            postgresql_where=text("graph_message_id IS NOT NULL"),
            sqlite_where=text("graph_message_id IS NOT NULL"),
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mailbox_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mailboxes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conversation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("email_conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    client_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("clients.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    project_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    folder_name: Mapped[str] = mapped_column(String(255), nullable=False, default="INBOX")
    uid_validity: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    external_uid: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # Provider-neutral idempotency key (derived IMAP identity or synthetic)
    external_message_id: Mapped[str] = mapped_column(String(512), nullable=False)
    graph_message_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    internet_message_id: Mapped[str | None] = mapped_column(String(998), nullable=True)
    in_reply_to: Mapped[str | None] = mapped_column(String(998), nullable=True)
    references_header: Mapped[str | None] = mapped_column(Text, nullable=True)
    from_address: Mapped[str] = mapped_column(String(320), nullable=False)
    from_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    to_recipients: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    cc_recipients: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    subject: Mapped[str] = mapped_column(String(998), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    body_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_preview: Mapped[str | None] = mapped_column(String(512), nullable=True)
    has_attachments: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attachments_metadata: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType,
        nullable=False,
        default=list,
    )
    ingestion_status: Mapped[IngestionStatus] = mapped_column(
        sa_enum(IngestionStatus, "ingestion_status", 32),
        nullable=False,
        default=IngestionStatus.RECEIVED,
    )
    processing_error_code: Mapped[str | None] = mapped_column(String(128), nullable=True)

    organization: Mapped[Organization] = relationship()
    mailbox: Mapped[Mailbox] = relationship(back_populates="emails")
    conversation: Mapped[EmailConversation | None] = relationship(
        back_populates="emails"
    )
    client: Mapped[Client | None] = relationship(back_populates="emails")
    project: Mapped[Project | None] = relationship(back_populates="emails")
    recipients: Mapped[list[EmailRecipient]] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
    )
    classifications: Mapped[list[EmailClassification]] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
    )
    corrections: Mapped[list[ClassificationCorrection]] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
    )
    tasks: Mapped[list[Task]] = relationship(back_populates="email")
    ai_action_items: Mapped[list[AiActionItem]] = relationship(back_populates="email")
    ai_jobs: Mapped[list[AiProcessingJob]] = relationship(back_populates="email")
