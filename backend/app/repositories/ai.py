"""Repositories for AI jobs, thread intelligence, and action items."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.constants import HUMAN_ACTION_EDIT_MODEL
from app.models.ai_action_item import AiActionItem
from app.models.ai_processing_job import AiBatchRun, AiProcessingJob
from app.models.email_classification import EmailClassification
from app.models.enums import ActionItemStatus, AiJobStatus, AiJobType, Priority
from app.models.thread_intelligence import ThreadIntelligence


class ThreadIntelligenceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_current(self, conversation_id: UUID) -> ThreadIntelligence | None:
        statement = select(ThreadIntelligence).where(
            ThreadIntelligence.conversation_id == conversation_id,
            ThreadIntelligence.is_current.is_(True),
        )
        return self._session.scalar(statement)

    def create(self, **kwargs) -> ThreadIntelligence:  # type: ignore[no-untyped-def]
        if kwargs.get("is_current", True):
            self._session.execute(
                update(ThreadIntelligence)
                .where(
                    ThreadIntelligence.conversation_id == kwargs["conversation_id"],
                    ThreadIntelligence.is_current.is_(True),
                )
                .values(is_current=False)
            )
        row = ThreadIntelligence(**kwargs)
        self._session.add(row)
        self._session.flush()
        return row


class ActionItemRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_org(
        self,
        organization_id: UUID,
        *,
        status: ActionItemStatus | None = None,
        conversation_id: UUID | None = None,
        email_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
        current_only: bool = True,
    ) -> list[AiActionItem]:
        statement = select(AiActionItem).where(
            AiActionItem.organization_id == organization_id
        )
        if current_only:
            statement = statement.where(AiActionItem.is_current.is_(True))
        if status is not None:
            statement = statement.where(AiActionItem.status == status)
        if conversation_id is not None:
            statement = statement.where(AiActionItem.conversation_id == conversation_id)
        if email_id is not None:
            statement = statement.where(AiActionItem.email_id == email_id)
        statement = (
            statement.order_by(AiActionItem.created_at.desc()).limit(limit).offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def get(self, action_item_id: UUID, organization_id: UUID) -> AiActionItem | None:
        item = self._session.get(AiActionItem, action_item_id)
        if item is None or item.organization_id != organization_id:
            return None
        return item

    def create(self, **kwargs) -> AiActionItem:  # type: ignore[no-untyped-def]
        item = AiActionItem(**kwargs)
        self._session.add(item)
        self._session.flush()
        return item

    def supersede_for_email(self, email_id: UUID) -> None:
        self.supersede_ai_for_emails([email_id])

    def supersede_ai_for_emails(self, email_ids: list[UUID]) -> None:
        """Mark current AI items not current. Human edits and history stay."""
        ids = [email_id for email_id in email_ids if email_id is not None]
        if not ids:
            return
        self._session.execute(
            update(AiActionItem)
            .where(
                AiActionItem.email_id.in_(ids),
                AiActionItem.is_current.is_(True),
                AiActionItem.model_name != HUMAN_ACTION_EDIT_MODEL,
            )
            .values(is_current=False)
        )

    def apply_human_edit(self, item: AiActionItem, changes: dict) -> AiActionItem:
        """Keep a non-current snapshot, then mark the current row as a human edit.

        Human edits are recognized by model_name == human-edit. Re-extraction
        must not supersede that row or insert a duplicate normalized title.
        """
        snapshot = AiActionItem(
            organization_id=item.organization_id,
            email_id=item.email_id,
            conversation_id=item.conversation_id,
            title=item.title,
            description=item.description,
            assigned_owner=item.assigned_owner,
            due_at=item.due_at,
            priority=item.priority,
            status=item.status,
            origin=item.origin,
            client_facing=item.client_facing,
            follow_up_required=item.follow_up_required,
            model_provider=item.model_provider,
            model_name=item.model_name,
            prompt_version=item.prompt_version,
            is_current=False,
        )
        self._session.add(snapshot)
        for key, value in changes.items():
            setattr(item, key, value)
        item.model_name = HUMAN_ACTION_EDIT_MODEL
        self._session.add(item)
        self._session.flush()
        return item


class AiJobRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def find_processing_for_email(
        self,
        email_id: UUID,
        job_type: AiJobType,
    ) -> AiProcessingJob | None:
        statement = select(AiProcessingJob).where(
            AiProcessingJob.email_id == email_id,
            AiProcessingJob.job_type == job_type,
            AiProcessingJob.status == AiJobStatus.PROCESSING,
        )
        return self._session.scalar(statement)

    def find_processing_for_conversation(
        self,
        conversation_id: UUID,
        job_type: AiJobType,
    ) -> AiProcessingJob | None:
        statement = select(AiProcessingJob).where(
            AiProcessingJob.conversation_id == conversation_id,
            AiProcessingJob.job_type == job_type,
            AiProcessingJob.status == AiJobStatus.PROCESSING,
        )
        return self._session.scalar(statement)

    def create_job(self, **kwargs) -> AiProcessingJob:  # type: ignore[no-untyped-def]
        job = AiProcessingJob(**kwargs)
        self._session.add(job)
        self._session.flush()
        return job

    def mark_processing(self, job: AiProcessingJob) -> AiProcessingJob:
        job.status = AiJobStatus.PROCESSING
        job.attempt_count = int(job.attempt_count or 0) + 1
        job.started_at = datetime.now(timezone.utc)
        job.last_error = None
        self._session.add(job)
        self._session.flush()
        return job

    def mark_completed(self, job: AiProcessingJob, *, model_provider: str, model_name: str) -> None:
        job.status = AiJobStatus.COMPLETED
        job.completed_at = datetime.now(timezone.utc)
        job.model_provider = model_provider
        job.model_name = model_name
        self._session.add(job)
        self._session.flush()

    def mark_failed(self, job: AiProcessingJob, error: str) -> None:
        job.status = AiJobStatus.FAILED
        job.completed_at = datetime.now(timezone.utc)
        job.last_error = error[:2000]
        self._session.add(job)
        self._session.flush()

    def create_batch(self, **kwargs) -> AiBatchRun:  # type: ignore[no-untyped-def]
        batch = AiBatchRun(**kwargs)
        self._session.add(batch)
        self._session.flush()
        return batch

    def get_batch(self, batch_id: UUID, organization_id: UUID) -> AiBatchRun | None:
        batch = self._session.get(AiBatchRun, batch_id)
        if batch is None or batch.organization_id != organization_id:
            return None
        return batch


class ClassificationQueryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_current(
        self,
        organization_id: UUID,
        *,
        category: str | None = None,
        priority: str | None = None,
        requires_human_review: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[EmailClassification]:
        from app.models.email import Email

        statement = (
            select(EmailClassification)
            .join(Email, Email.id == EmailClassification.email_id)
            .where(
                Email.organization_id == organization_id,
                EmailClassification.is_current.is_(True),
            )
        )
        if category is not None:
            statement = statement.where(EmailClassification.category == category)
        if priority is not None:
            statement = statement.where(EmailClassification.priority == priority)
        if requires_human_review is not None:
            statement = statement.where(
                EmailClassification.requires_human_review.is_(requires_human_review)
            )
        statement = (
            statement.order_by(EmailClassification.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def has_current_for_prompt(
        self,
        email_id: UUID,
        *,
        prompt_version: str,
        model_provider: str,
        model_name: str,
    ) -> EmailClassification | None:
        statement = select(EmailClassification).where(
            EmailClassification.email_id == email_id,
            EmailClassification.is_current.is_(True),
            EmailClassification.prompt_version == prompt_version,
            EmailClassification.model_provider == model_provider,
            EmailClassification.model_name == model_name,
        )
        return self._session.scalar(statement)
