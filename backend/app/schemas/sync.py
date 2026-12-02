"""Schemas for Zoho IMAP sync/backfill APIs."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import SyncMode, SyncStatus


class BackfillRequest(BaseModel):
    mailbox_id: UUID
    folder_name: str | None = Field(default=None, max_length=255)
    max_batches: int | None = Field(default=None, ge=1, le=1000)


class SyncRequest(BaseModel):
    mailbox_id: UUID
    folder_name: str | None = Field(default=None, max_length=255)
    max_batches: int | None = Field(default=None, ge=1, le=1000)


class SyncRunResponse(BaseModel):
    mailbox_id: UUID
    folder_name: str
    mode: str
    imported: int
    skipped: int
    processed_uid_count: int
    backfill_completed: bool
    last_processed_uid: int | None
    message: str


class SyncStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    mailbox_id: UUID
    folder_name: str
    uid_validity: int | None
    sync_mode: SyncMode
    backfill_start_date: date | None
    backfill_boundary_uid: int | None
    last_backfill_uid: int | None
    last_processed_uid: int | None
    backfill_completed: bool
    backfill_total_candidates: int | None
    historical_emails_imported: int
    last_synced_at: datetime | None
    sync_status: SyncStatus
    last_error: str | None


class ThreadRead(BaseModel):
    id: UUID
    mailbox_id: UUID
    external_conversation_id: str
    subject_normalized: str | None
    latest_email_at: datetime | None
    email_ids: list[UUID]
