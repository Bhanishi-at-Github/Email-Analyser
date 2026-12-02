"""API schemas for AI classification, thread intelligence, action items, and batches."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    ActionItemOrigin,
    ActionItemStatus,
    AiJobStatus,
    ConversationStatus,
    EmailCategory,
    Priority,
    Sentiment,
)
from app.schemas.classification import ClassificationRead


class ClassifyEmailRequest(BaseModel):
    force: bool = False
    extract_action_items: bool = True


class ClassifyThreadRequest(BaseModel):
    force: bool = False
    extract_action_items: bool = True


class BatchClassifyRequest(BaseModel):
    mailbox_id: UUID | None = None
    email_ids: list[UUID] | None = None
    force: bool = False
    # Default None → settings.ai_batch_size (safe; does not auto-run all 177).
    limit: int | None = Field(default=None, ge=1, le=1000)
    only_unclassified: bool = True
    extract_action_items: bool = True
    analyze_threads: bool = True
    force_threads: bool = False


class BatchRetryRequest(BaseModel):
    extract_action_items: bool = True
    analyze_threads: bool = True


class ReprocessRequest(BaseModel):
    extract_action_items: bool = True


class ThreadIntelligenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    conversation_id: UUID
    model_provider: str
    model_name: str
    prompt_version: str
    overall_summary: str
    primary_issue: str | None
    conversation_status: ConversationStatus
    primary_category: EmailCategory | None
    latest_client_request: str | None
    latest_internal_response: str | None
    client_waiting: bool
    issue_resolved: bool
    pending_actions: list[str]
    outstanding_commitments: list[str]
    follow_up_requirements: list[str]
    latest_deadline_at: datetime | None
    latest_deadline_source_text: str | None
    evidence: list[str]
    explanation: str | None
    confidence: Decimal
    requires_human_review: bool
    is_current: bool
    created_at: datetime


class ActionItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    email_id: UUID | None
    conversation_id: UUID | None
    title: str
    description: str | None
    assigned_owner: str | None
    due_at: datetime | None
    priority: Priority
    status: ActionItemStatus
    origin: ActionItemOrigin = ActionItemOrigin.AI_SUGGESTION
    client_facing: bool
    follow_up_required: bool
    model_provider: str
    model_name: str
    prompt_version: str
    is_current: bool
    created_at: datetime
    updated_at: datetime


class ActionItemUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    description: str | None = None
    assigned_owner: str | None = Field(default=None, max_length=255)
    due_at: datetime | None = None
    priority: Priority | None = None
    status: ActionItemStatus | None = None
    origin: ActionItemOrigin | None = None
    client_facing: bool | None = None
    follow_up_required: bool | None = None


class BatchRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    status: AiJobStatus
    force_reprocess: bool
    total_count: int
    pending_count: int
    processing_count: int
    completed_count: int
    failed_count: int
    skipped_count: int
    threads_processed_count: int = 0
    threads_failed_count: int = 0
    failure_summary: list[dict[str, Any]]
    request_options: dict[str, Any] = Field(default_factory=dict)
    target_email_ids: list[str] = Field(default_factory=list)
    completed_email_ids: list[str] = Field(default_factory=list)
    skipped_email_ids: list[str] = Field(default_factory=list)
    model_provider: str | None = None
    model_name: str | None = None
    prompt_version: str | None = None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class BatchFailedItem(BaseModel):
    email_id: UUID
    error: str
    retryable: bool = False


class BatchSummaryRead(BaseModel):
    batch: BatchRunRead
    failed_emails: list[BatchFailedItem] = Field(default_factory=list)
    remaining_count: int = 0
    progress_percent: float = 0.0


class ClassifyEmailResponse(BaseModel):
    classification: ClassificationRead
    action_items: list[ActionItemRead] = Field(default_factory=list)
    skipped: bool = False
    message: str | None = None


class ClassifyThreadResponse(BaseModel):
    intelligence: ThreadIntelligenceRead
    action_items: list[ActionItemRead] = Field(default_factory=list)
    skipped: bool = False
    message: str | None = None
