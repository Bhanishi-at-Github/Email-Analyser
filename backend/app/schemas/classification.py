"""Classification and correction schemas (Pydantic v2)."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import EmailCategory, Priority, Sentiment

EditableClassificationField = Literal["category", "priority", "summary"]


class ClassificationCreate(BaseModel):
    """Validated AI output before persistence."""

    email_id: UUID
    model_provider: str = Field(max_length=64)
    model_name: str = Field(max_length=128)
    prompt_version: str = Field(max_length=64)
    category: EmailCategory
    priority: Priority
    sentiment: Sentiment
    summary: str = Field(min_length=1, max_length=2000)
    response_required: bool = False
    action_required: bool = False
    client_waiting: bool = False
    follow_up_required: bool = False
    deadline_detected: bool = False
    commitment_detected: bool = False
    commitment_description: str | None = None
    key_points: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    explanation: str | None = None
    client_name: str | None = Field(default=None, max_length=255)
    project_name: str | None = Field(default=None, max_length=255)
    deadline_at: datetime | None = None
    deadline_source_text: str | None = Field(default=None, max_length=512)
    suggested_actions: list[str] = Field(default_factory=list)
    confidence: Decimal = Field(ge=0, le=1)
    requires_human_review: bool = True
    raw_output: dict[str, Any] | None = None
    is_current: bool = True

    @field_validator("client_name", "project_name", "deadline_source_text", "commitment_description")
    @classmethod
    def empty_string_to_none(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            return None
        return value


class ClassificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email_id: UUID
    model_provider: str
    model_name: str
    prompt_version: str
    category: EmailCategory
    priority: Priority
    sentiment: Sentiment
    summary: str
    response_required: bool
    action_required: bool
    client_waiting: bool = False
    follow_up_required: bool = False
    deadline_detected: bool = False
    commitment_detected: bool = False
    commitment_description: str | None = None
    key_points: list[str] = []
    evidence: list[str] = []
    explanation: str | None = None
    client_name: str | None
    project_name: str | None
    deadline_at: datetime | None
    deadline_source_text: str | None
    suggested_actions: list[str]
    confidence: Decimal
    requires_human_review: bool
    is_current: bool
    created_at: datetime


class ClassificationCorrectionCreate(BaseModel):
    """Single-field correction recorded for audit."""

    email_id: UUID
    actor_user_id: UUID
    field_name: EditableClassificationField
    old_value: Any
    new_value: Any


class ClassificationCorrectionRequest(BaseModel):
    """Allowlisted human corrections for the current classification."""

    category: EmailCategory | None = None
    priority: Priority | None = None
    summary: str | None = Field(default=None, min_length=1, max_length=2000)
    actor_user_id: UUID | None = None

