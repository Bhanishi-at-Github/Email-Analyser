"""Email and thread AI intelligence orchestration."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm_schemas import (
    ActionItemsLLMResult,
    EmailClassificationLLMResult,
    ThreadIntelligenceLLMResult,
)
from app.ai.prompts import (
    ACTION_ITEMS_SYSTEM,
    ACTION_OUTPUT_SCHEMA_HINT,
    EMAIL_CLASSIFIER_SYSTEM,
    EMAIL_OUTPUT_SCHEMA_HINT,
    THREAD_INTELLIGENCE_SYSTEM,
    THREAD_OUTPUT_SCHEMA_HINT,
    wrap_untrusted_email_block,
    wrap_untrusted_thread_block,
)
from app.ai.provider import AIProvider, AIProviderError, get_ai_provider
from app.config import Settings, get_settings
from app.constants import HUMAN_CORRECTION_MODEL
from app.models.email import Email
from app.models.email_conversation import EmailConversation
from app.models.enums import AiJobStatus, AiJobType, Priority
from app.repositories.ai import (
    ActionItemRepository,
    AiJobRepository,
    ClassificationQueryRepository,
    ThreadIntelligenceRepository,
)
from app.repositories.classification import ClassificationRepository
from app.repositories.email import EmailRepository
from app.schemas.ai import (
    ActionItemRead,
    ClassifyEmailResponse,
    ClassifyThreadResponse,
    ThreadIntelligenceRead,
)
from app.schemas.classification import ClassificationCreate, ClassificationRead
from app.services.ai_guards import (
    apply_action_item_guards,
    apply_classification_guards,
    is_insufficient_email,
    normalize_action_title,
)
from app.services.classification import ClassificationService

logger = logging.getLogger(__name__)


class EmailIntelligenceService:
    def __init__(
        self,
        session: Session,
        *,
        provider: AIProvider | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._provider = provider or get_ai_provider(self._settings)
        self._emails = EmailRepository(session)
        self._classifications = ClassificationRepository(session)
        self._classification_service = ClassificationService(session)
        self._classification_query = ClassificationQueryRepository(session)
        self._threads = ThreadIntelligenceRepository(session)
        self._actions = ActionItemRepository(session)
        self._jobs = AiJobRepository(session)

    def classify_email(
        self,
        *,
        organization_id: UUID,
        email_id: UUID,
        force: bool = False,
        extract_action_items: bool = True,
        batch_id: UUID | None = None,
    ) -> ClassifyEmailResponse:
        email = self._emails.get_by_id(email_id, organization_id=organization_id)
        if email is None:
            raise ValueError("Email not found")

        prompt_version = self._settings.ai_email_prompt_version
        existing = self._classifications.get_current_for_email(email_id)
        if existing is not None and existing.model_name == HUMAN_CORRECTION_MODEL:
            actions = self._actions.list_for_org(
                organization_id,
                email_id=email_id,
                limit=100,
            )
            return ClassifyEmailResponse(
                classification=ClassificationRead.model_validate(existing),
                action_items=[ActionItemRead.model_validate(a) for a in actions],
                skipped=True,
                message="Human correction preserved; AI reprocess skipped",
            )
        if (
            existing is not None
            and not force
            and existing.prompt_version == prompt_version
            and existing.model_provider == self._provider.provider_name
            and existing.model_name == self._provider.model_name
        ):
            actions = self._actions.list_for_org(
                organization_id,
                email_id=email_id,
                limit=100,
            )
            return ClassifyEmailResponse(
                classification=ClassificationRead.model_validate(existing),
                action_items=[ActionItemRead.model_validate(a) for a in actions],
                skipped=True,
                message="Current classification already exists for this model/prompt",
            )

        if self._jobs.find_processing_for_email(email_id, AiJobType.EMAIL_CLASSIFY):
            raise RuntimeError("Email classification already in progress")

        job = self._jobs.create_job(
            organization_id=organization_id,
            email_id=email_id,
            conversation_id=email.conversation_id,
            batch_id=batch_id,
            job_type=AiJobType.EMAIL_CLASSIFY,
            status=AiJobStatus.PENDING,
            prompt_version=prompt_version,
            max_attempts=self._settings.ai_max_retries,
        )
        self._jobs.mark_processing(job)

        try:
            raw = self._call_provider_email(email)
            parsed = apply_classification_guards(
                EmailClassificationLLMResult.model_validate(raw),
                subject=email.subject,
                body_text=email.body_text or "",
                review_threshold=self._settings.classification_confidence_review_threshold,
            )
            payload = ClassificationCreate(
                email_id=email.id,
                model_provider=self._provider.provider_name,
                model_name=self._provider.model_name,
                prompt_version=prompt_version,
                category=parsed.category,
                priority=parsed.priority,
                sentiment=parsed.sentiment,
                summary=parsed.summary,
                response_required=parsed.response_required,
                action_required=parsed.action_required,
                client_waiting=parsed.client_waiting,
                follow_up_required=parsed.follow_up_required,
                deadline_detected=parsed.deadline_detected,
                commitment_detected=parsed.commitment_detected,
                commitment_description=parsed.commitment_description,
                key_points=parsed.key_points,
                evidence=parsed.evidence,
                explanation=parsed.explanation,
                client_name=parsed.client_name,
                project_name=parsed.project_name,
                deadline_at=parsed.deadline.value,
                deadline_source_text=parsed.deadline.source_text,
                suggested_actions=parsed.suggested_actions,
                confidence=parsed.confidence,
                requires_human_review=parsed.requires_human_review,
                raw_output=raw,
                is_current=True,
            )
            classification = self._classification_service.store_classification(
                payload,
                organization_id=organization_id,
            )

            action_reads: list[ActionItemRead] = []
            if extract_action_items:
                action_reads = self._extract_and_store_actions(
                    organization_id=organization_id,
                    email=email,
                    conversation_id=email.conversation_id,
                    classification_priority=classification.priority,
                    action_required=classification.action_required,
                )

            self._jobs.mark_completed(
                job,
                model_provider=self._provider.provider_name,
                model_name=self._provider.model_name,
            )
            self._session.flush()
            return ClassifyEmailResponse(
                classification=classification,
                action_items=action_reads,
                skipped=False,
            )
        except (AIProviderError, ValidationError, ValueError) as exc:
            self._jobs.mark_failed(job, str(exc))
            self._session.flush()
            raise
        except Exception as exc:
            self._jobs.mark_failed(job, str(exc))
            self._session.flush()
            raise

    def analyze_thread(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        force: bool = False,
        extract_action_items: bool = True,
    ) -> ClassifyThreadResponse:
        """Classify a full conversation (thread_id == conversation_id).

        Creates thread intelligence when missing. With force=true, supersedes
        the previous current row and regenerates from all org emails in the thread.
        """
        conversation = self._session.get(EmailConversation, conversation_id)
        if conversation is None:
            raise ValueError("Thread not found")

        # Ensure the conversation is reachable via this organization's emails.
        emails = list(
            self._session.scalars(
                select(Email)
                .where(
                    Email.conversation_id == conversation_id,
                    Email.organization_id == organization_id,
                )
                .order_by(Email.received_at.asc())
            ).all()
        )
        if not emails:
            raise ValueError("Thread not found")

        prompt_version = self._settings.ai_thread_prompt_version
        existing = self._threads.get_current(conversation_id)
        if (
            existing is not None
            and not force
            and existing.organization_id == organization_id
            and existing.prompt_version == prompt_version
            and existing.model_provider == self._provider.provider_name
            and existing.model_name == self._provider.model_name
        ):
            actions = self._actions.list_for_org(
                organization_id,
                conversation_id=conversation_id,
                limit=100,
            )
            return ClassifyThreadResponse(
                intelligence=ThreadIntelligenceRead.model_validate(existing),
                action_items=[ActionItemRead.model_validate(a) for a in actions],
                skipped=True,
                message="Current thread intelligence already exists for this model/prompt",
            )

        if self._jobs.find_processing_for_conversation(
            conversation_id,
            AiJobType.THREAD_INTELLIGENCE,
        ):
            raise RuntimeError("Thread analysis already in progress")

        job = self._jobs.create_job(
            organization_id=organization_id,
            email_id=emails[-1].id,
            conversation_id=conversation_id,
            job_type=AiJobType.THREAD_INTELLIGENCE,
            status=AiJobStatus.PENDING,
            prompt_version=prompt_version,
            max_attempts=self._settings.ai_max_retries,
        )
        self._jobs.mark_processing(job)

        try:
            raw = self._call_provider_thread(emails)
            parsed = ThreadIntelligenceLLMResult.model_validate(raw)
            row = self._threads.create(
                organization_id=organization_id,
                conversation_id=conversation_id,
                model_provider=self._provider.provider_name,
                model_name=self._provider.model_name,
                prompt_version=prompt_version,
                overall_summary=parsed.overall_summary,
                primary_issue=parsed.primary_issue,
                conversation_status=parsed.conversation_status,
                primary_category=parsed.primary_category,
                latest_client_request=parsed.latest_client_request,
                latest_internal_response=parsed.latest_internal_response,
                client_waiting=parsed.client_waiting,
                issue_resolved=parsed.issue_resolved,
                pending_actions=parsed.pending_actions,
                outstanding_commitments=parsed.outstanding_commitments,
                follow_up_requirements=parsed.follow_up_requirements,
                latest_deadline_at=parsed.latest_deadline.value,
                latest_deadline_source_text=parsed.latest_deadline.source_text,
                evidence=parsed.evidence,
                explanation=parsed.explanation,
                confidence=parsed.confidence,
                requires_human_review=(
                    parsed.requires_human_review
                    or float(parsed.confidence)
                    < self._settings.classification_confidence_review_threshold
                ),
                raw_output=raw,
                is_current=True,
            )

            action_reads: list[ActionItemRead] = []
            if extract_action_items:
                latest_cls = self._classifications.get_current_for_email(emails[-1].id)
                thread_priority = (
                    latest_cls.priority if latest_cls is not None else Priority.MEDIUM
                )
                thread_action_required = (
                    latest_cls.action_required if latest_cls is not None else None
                )
                action_reads = self._extract_and_store_actions(
                    organization_id=organization_id,
                    email=emails[-1],
                    conversation_id=conversation_id,
                    all_emails=emails,
                    classification_priority=thread_priority,
                    action_required=thread_action_required,
                )

            self._jobs.mark_completed(
                job,
                model_provider=self._provider.provider_name,
                model_name=self._provider.model_name,
            )
            self._session.flush()
            return ClassifyThreadResponse(
                intelligence=ThreadIntelligenceRead.model_validate(row),
                action_items=action_reads,
                skipped=False,
            )
        except (AIProviderError, ValidationError, ValueError) as exc:
            self._jobs.mark_failed(job, str(exc))
            self._session.flush()
            raise
        except Exception as exc:
            self._jobs.mark_failed(job, str(exc))
            self._session.flush()
            raise

    def _call_provider_email(self, email: Email) -> dict[str, Any]:
        user = wrap_untrusted_email_block(
            subject=email.subject,
            from_address=email.from_address,
            received_at=email.received_at,
            body_text=email.body_text or "",
        )
        logger.info(
            "Classifying email_id=%s provider=%s model=%s",
            email.id,
            self._provider.provider_name,
            self._provider.model_name,
        )
        return self._provider.complete_json(
            system=EMAIL_CLASSIFIER_SYSTEM,
            user=user,
            schema_hint=EMAIL_OUTPUT_SCHEMA_HINT,
        )

    def _call_provider_thread(self, emails: list[Email]) -> dict[str, Any]:
        messages = [
            {
                "id": str(email.id),
                "from_address": email.from_address,
                "received_at": email.received_at.isoformat() if email.received_at else None,
                "subject": email.subject,
                "body_text": email.body_text or "",
            }
            for email in emails
        ]
        user = wrap_untrusted_thread_block(messages)
        logger.info(
            "Analyzing thread with %s messages provider=%s",
            len(emails),
            self._provider.provider_name,
        )
        return self._provider.complete_json(
            system=THREAD_INTELLIGENCE_SYSTEM,
            user=user,
            schema_hint=THREAD_OUTPUT_SCHEMA_HINT,
        )

    def _extract_and_store_actions(
        self,
        *,
        organization_id: UUID,
        email: Email,
        conversation_id: UUID | None,
        classification_priority: Priority,
        all_emails: list[Email] | None = None,
        action_required: bool | None = None,
    ) -> list[ActionItemRead]:
        subject = email.subject
        body_text = email.body_text or ""
        if all_emails:
            user = wrap_untrusted_thread_block(
                [
                    {
                        "id": str(item.id),
                        "from_address": item.from_address,
                        "received_at": item.received_at.isoformat()
                        if item.received_at
                        else None,
                        "subject": item.subject,
                        "body_text": item.body_text or "",
                    }
                    for item in all_emails
                ]
            )
            # Use combined text for insufficient/origin heuristics.
            body_text = "\n".join((item.body_text or "") for item in all_emails)
            subject = all_emails[-1].subject
        else:
            user = wrap_untrusted_email_block(
                subject=email.subject,
                from_address=email.from_address,
                received_at=email.received_at,
                body_text=body_text,
            )

        raw = self._provider.complete_json(
            system=ACTION_ITEMS_SYSTEM,
            user=user,
            schema_hint=ACTION_OUTPUT_SCHEMA_HINT,
        )
        parsed = apply_action_item_guards(
            ActionItemsLLMResult.model_validate(raw),
            classification_priority=classification_priority,
            subject=subject,
            body_text=body_text,
            insufficient=is_insufficient_email(subject=subject, body_text=body_text),
            action_required=action_required,
        )

        # Supersede AI rows only. Human edits stay current and block a duplicate title.
        if all_emails is not None:
            self._actions.supersede_ai_for_emails([item.id for item in all_emails])
        elif email.id is not None:
            self._actions.supersede_ai_for_emails([email.id])

        if conversation_id is not None:
            protected_rows = self._actions.list_for_org(
                organization_id,
                conversation_id=conversation_id,
                limit=500,
            )
        else:
            protected_rows = self._actions.list_for_org(
                organization_id,
                email_id=email.id,
                limit=500,
            )
        protected_titles = {normalize_action_title(row.title) for row in protected_rows}

        created: list[ActionItemRead] = []
        email_ids = {item.id for item in (all_emails or [email])}
        for item in parsed.action_items:
            title_key = normalize_action_title(item.title)
            if title_key and title_key in protected_titles:
                continue
            protected_titles.add(title_key)
            source_email_id = (
                item.source_email_id if item.source_email_id in email_ids else email.id
            )
            row = self._actions.create(
                organization_id=organization_id,
                email_id=source_email_id,
                conversation_id=conversation_id,
                title=item.title,
                description=item.description,
                assigned_owner=item.assigned_owner,
                due_at=item.due_at,
                priority=item.priority,
                status=item.status,
                origin=item.origin,
                client_facing=item.client_facing,
                follow_up_required=item.follow_up_required,
                model_provider=self._provider.provider_name,
                model_name=self._provider.model_name,
                prompt_version=self._settings.ai_action_prompt_version,
                is_current=True,
            )
            created.append(ActionItemRead.model_validate(row))
        return created
