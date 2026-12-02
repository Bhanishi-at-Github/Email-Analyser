"""Pydantic schemas that validate raw LLM JSON before persistence."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import (
    ActionItemOrigin,
    ActionItemStatus,
    ConversationStatus,
    EmailCategory,
    Priority,
    Sentiment,
)


class DeadlineHint(BaseModel):
    value: datetime | None = None
    source_text: str | None = Field(default=None, max_length=512)

    @field_validator("source_text")
    @classmethod
    def empty_to_none(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            return None
        return value


class EmailClassificationLLMResult(BaseModel):
    category: EmailCategory
    priority: Priority
    sentiment: Sentiment
    summary: str = Field(min_length=1, max_length=2000)
    key_points: list[str] = Field(default_factory=list)
    response_required: bool = False
    action_required: bool = False
    client_waiting: bool = False
    follow_up_required: bool = False
    deadline_detected: bool = False
    deadline: DeadlineHint = Field(default_factory=DeadlineHint)
    commitment_detected: bool = False
    commitment_description: str | None = None
    client_name: str | None = Field(default=None, max_length=255)
    project_name: str | None = Field(default=None, max_length=255)
    suggested_actions: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    explanation: str | None = Field(default=None, max_length=1000)
    confidence: Decimal = Field(ge=0, le=1)
    requires_human_review: bool = True

    @model_validator(mode="after")
    def align_deadline_flags(self) -> EmailClassificationLLMResult:
        if self.deadline.value is None and self.deadline.source_text is None:
            self.deadline_detected = False
        elif self.deadline.value is not None or self.deadline.source_text:
            self.deadline_detected = True
        if not self.commitment_detected:
            self.commitment_description = None
        return self


class ThreadIntelligenceLLMResult(BaseModel):
    overall_summary: str = Field(min_length=1, max_length=4000)
    primary_issue: str | None = None
    conversation_status: ConversationStatus
    primary_category: EmailCategory | None = None
    latest_client_request: str | None = None
    latest_internal_response: str | None = None
    client_waiting: bool = False
    issue_resolved: bool = False
    pending_actions: list[str] = Field(default_factory=list)
    outstanding_commitments: list[str] = Field(default_factory=list)
    follow_up_requirements: list[str] = Field(default_factory=list)
    latest_deadline: DeadlineHint = Field(default_factory=DeadlineHint)
    evidence: list[str] = Field(default_factory=list)
    explanation: str | None = Field(default=None, max_length=1000)
    confidence: Decimal = Field(ge=0, le=1)
    requires_human_review: bool = True


class ActionItemLLMResult(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: str | None = None
    assigned_owner: str | None = Field(default=None, max_length=255)
    due_at: datetime | None = None
    priority: Priority = Priority.MEDIUM
    status: ActionItemStatus = ActionItemStatus.OPEN
    origin: ActionItemOrigin = ActionItemOrigin.AI_SUGGESTION
    client_facing: bool = False
    follow_up_required: bool = False
    source_email_id: UUID | None = None


class ActionItemsLLMResult(BaseModel):
    action_items: list[ActionItemLLMResult] = Field(default_factory=list)


def parse_llm_json(model_cls: type[BaseModel], payload: dict[str, Any]) -> BaseModel:
    return model_cls.model_validate(payload)
