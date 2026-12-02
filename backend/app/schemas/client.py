"""Client API schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    primary_email: EmailStr | None = None
    notes: str | None = None
    is_active: bool = True


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    primary_email: EmailStr | None = None
    notes: str | None = None
    is_active: bool | None = None


class ClientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    primary_email: str | None
    notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
