"""Mailbox API schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import MailboxType


class MailboxCreate(BaseModel):
    mailbox_address: EmailStr
    display_name: str = Field(min_length=1, max_length=255)
    mailbox_type: MailboxType = MailboxType.USER
    is_active: bool = True


class MailboxRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    mailbox_address: str
    display_name: str
    mailbox_type: MailboxType
    is_active: bool
    last_sync_at: datetime | None
    created_at: datetime
    updated_at: datetime
