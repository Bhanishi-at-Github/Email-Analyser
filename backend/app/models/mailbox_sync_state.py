"""Persistent IMAP synchronization checkpoint per mailbox folder."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base
from app.models.enums import SyncMode, SyncStatus, sa_enum
from app.models.mixins import TimestampMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.mailbox import Mailbox


class MailboxSyncState(UUIDPrimaryKeyMixin, TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "mailbox_sync_states"
    __table_args__ = (
        UniqueConstraint(
            "mailbox_id",
            "folder_name",
            name="uq_mailbox_sync_states_mailbox_folder",
        ),
    )

    mailbox_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mailboxes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    folder_name: Mapped[str] = mapped_column(String(255), nullable=False, default="INBOX")
    uid_validity: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sync_mode: Mapped[SyncMode] = mapped_column(
        sa_enum(SyncMode, "sync_mode", 32),
        nullable=False,
        default=SyncMode.IDLE,
    )
    backfill_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    backfill_boundary_uid: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_backfill_uid: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_processed_uid: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    backfill_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    backfill_total_candidates: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    backfill_imported_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    sync_status: Mapped[SyncStatus] = mapped_column(
        sa_enum(SyncStatus, "sync_status", 32),
        nullable=False,
        default=SyncStatus.IDLE,
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    mailbox: Mapped[Mailbox] = relationship(back_populates="sync_states")
