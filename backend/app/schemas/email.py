"""Email create/read schemas used by APIs and the ingestion service."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import IngestionStatus


class EmailCreate(BaseModel):
    """Validated payload for persisting an ingested mailbox message."""

    organization_id: UUID
    mailbox_id: UUID
    conversation_id: UUID | None = None
    client_id: UUID | None = None
    project_id: UUID | None = None
    folder_name: str = "INBOX"
    uid_validity: int | None = None
    external_uid: int | None = None
    external_message_id: str = Field(min_length=1, max_length=512)
    graph_message_id: str | None = Field(default=None, max_length=512)
    internet_message_id: str | None = Field(default=None, max_length=998)
    in_reply_to: str | None = Field(default=None, max_length=998)
    references_header: str | None = None
    from_address: str = Field(min_length=1, max_length=320)
    from_name: str | None = Field(default=None, max_length=255)
    to_recipients: list[dict[str, Any]] = Field(default_factory=list)
    cc_recipients: list[dict[str, Any]] = Field(default_factory=list)
    subject: str = Field(max_length=998)
    received_at: datetime
    body_text: str = ""
    body_html: str | None = None
    body_preview: str | None = Field(default=None, max_length=512)
    has_attachments: bool = False
    attachments_metadata: list[dict[str, Any]] = Field(default_factory=list)
    ingestion_status: IngestionStatus = IngestionStatus.RECEIVED


class EmailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    mailbox_id: UUID
    conversation_id: UUID | None
    client_id: UUID | None
    project_id: UUID | None
    folder_name: str
    uid_validity: int | None
    external_uid: int | None
    external_message_id: str
    graph_message_id: str | None
    internet_message_id: str | None
    in_reply_to: str | None = None
    references_header: str | None = None
    from_address: str
    from_name: str | None
    to_recipients: list[dict[str, Any]]
    cc_recipients: list[dict[str, Any]]
    subject: str
    received_at: datetime
    body_preview: str | None
    body_text: str | None = None
    body_html: str | None = None
    has_attachments: bool
    attachments_metadata: list[dict[str, Any]] = Field(default_factory=list)
    ingestion_status: IngestionStatus
    processing_error_code: str | None
    created_at: datetime
    updated_at: datetime


class IngestEmailResult(BaseModel):
    """Outcome of an idempotent ingest attempt."""

    email: EmailRead
    created: bool


class MockEmailIngestRequest(BaseModel):
    """Synthetic email payload for local testing (no live mailbox access)."""

    mailbox_id: UUID
    external_message_id: str = Field(min_length=1, max_length=512)
    graph_message_id: str | None = Field(default=None, max_length=512)
    internet_message_id: str | None = Field(default=None, max_length=998)
    external_conversation_id: str | None = Field(default=None, max_length=512)
    from_address: EmailStr
    from_name: str | None = Field(default=None, max_length=255)
    to_recipients: list[dict[str, Any]] = Field(default_factory=list)
    cc_recipients: list[dict[str, Any]] = Field(default_factory=list)
    subject: str = Field(max_length=998)
    received_at: datetime | None = None
    body_text: str = Field(default="Synthetic email body for local testing.")
    body_preview: str | None = Field(default=None, max_length=512)
    has_attachments: bool = False
    client_id: UUID | None = None
    project_id: UUID | None = None
