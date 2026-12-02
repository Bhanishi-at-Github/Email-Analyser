"""Unit tests for AI post-processing guards and classification consistency."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.ai.llm_schemas import (
    ActionItemLLMResult,
    ActionItemsLLMResult,
    EmailClassificationLLMResult,
)
from app.ai.mock_provider import MockAIProvider
from app.models.email import Email
from app.models.enums import (
    ActionItemOrigin,
    EmailCategory,
    IngestionStatus,
    Priority,
    Sentiment,
)
from app.models.mailbox import Mailbox
from app.models.organization import Organization
from app.models.user import User
from app.repositories.ai import ActionItemRepository
from app.repositories.classification import ClassificationRepository
from app.services.ai_guards import (
    align_action_priority,
    apply_action_item_guards,
    apply_classification_guards,
    dedupe_action_items,
    is_insufficient_email,
)
from app.services.classification import ClassificationService
from app.services.email_intelligence import EmailIntelligenceService


def _email_row(
    *,
    organization: Organization,
    mailbox: Mailbox,
    subject: str,
    body: str,
) -> Email:
    return Email(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        external_message_id=f"ext-{uuid4()}",
        from_address="client@example.com",
        to_recipients=[{"address": "bhanishi.sharma@certaintyinfotech.com"}],
        cc_recipients=[],
        subject=subject,
        received_at=datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc),
        body_text=body,
        body_preview=body[:100],
        has_attachments=False,
        ingestion_status=IngestionStatus.PROCESSED,
    )


def test_insufficient_subject_only_and_short_body() -> None:
    assert is_insufficient_email(subject="Quick question", body_text="") is True
    assert is_insufficient_email(subject="Hi", body_text="Hi") is True
    assert is_insufficient_email(subject="Status?", body_text="Please update.") is True
    assert (
        is_insufficient_email(
            subject="Production outage",
            body_text=(
                "The checkout service has been down for 20 minutes affecting all "
                "customers. Please investigate immediately and confirm ETA."
            ),
        )
        is False
    )


def test_ambiguous_email_forces_low_confidence_and_review() -> None:
    parsed = EmailClassificationLLMResult(
        category=EmailCategory.GENERAL_COMMUNICATION,
        priority=Priority.LOW,
        sentiment=Sentiment.NEUTRAL,
        summary="Ambiguous note",
        confidence=Decimal("0.80"),
        requires_human_review=False,
        commitment_detected=True,
        commitment_description="Maybe we should follow up",
        suggested_actions=["Ask for clarification"],
    )
    guarded = apply_classification_guards(
        parsed,
        subject="Update?",
        body_text="Thoughts?",
    )
    assert guarded.requires_human_review is True
    assert float(guarded.confidence) <= 0.35
    assert guarded.commitment_detected is False
    assert guarded.commitment_description is None


def test_inferred_action_is_not_commitment() -> None:
    parsed = EmailClassificationLLMResult(
        category=EmailCategory.GENERAL_COMMUNICATION,
        priority=Priority.LOW,
        sentiment=Sentiment.NEUTRAL,
        summary="Vague",
        confidence=Decimal("0.40"),
        commitment_detected=True,
        commitment_description="Ask for clarification",
    )
    guarded = apply_classification_guards(
        parsed,
        subject="Hello",
        body_text="Just checking in when you have a moment.",
    )
    assert guarded.commitment_detected is False


def test_explicit_commitment_preserved() -> None:
    parsed = EmailClassificationLLMResult(
        category=EmailCategory.REQUIREMENT,
        priority=Priority.MEDIUM,
        sentiment=Sentiment.NEUTRAL,
        summary="Commitment present",
        confidence=Decimal("0.91"),
        requires_human_review=False,
        commitment_detected=True,
        commitment_description="We will deliver the patch by Friday",
    )
    guarded = apply_classification_guards(
        parsed,
        subject="Patch delivery",
        body_text="We will deliver the patch by Friday after QA.",
    )
    assert guarded.commitment_detected is True
    assert guarded.commitment_description


def test_conflicting_priorities_are_aligned() -> None:
    assert (
        align_action_priority(
            classification_priority=Priority.LOW,
            action_priority=Priority.MEDIUM,
            origin=ActionItemOrigin.AI_SUGGESTION,
        )
        == Priority.LOW
    )
    assert (
        align_action_priority(
            classification_priority=Priority.LOW,
            action_priority=Priority.HIGH,
            origin=ActionItemOrigin.EXPLICIT_REQUEST,
        )
        == Priority.LOW
    )

    parsed = ActionItemsLLMResult(
        action_items=[
            ActionItemLLMResult(
                title="Ask for clarification",
                priority=Priority.MEDIUM,
                origin=ActionItemOrigin.AI_SUGGESTION,
            ),
            ActionItemLLMResult(
                title="Please send the logs",
                priority=Priority.HIGH,
                origin=ActionItemOrigin.EXPLICIT_REQUEST,
            ),
        ]
    )
    guarded = apply_action_item_guards(
        parsed,
        classification_priority=Priority.LOW,
        subject="Need info",
        body_text="Please send the logs when you can.",
        insufficient=True,
    )
    assert all(item.priority == Priority.LOW for item in guarded.action_items)
    origins = {item.title: item.origin for item in guarded.action_items}
    assert origins["Ask for clarification"] == ActionItemOrigin.AI_SUGGESTION
    assert origins["Please send the logs"] == ActionItemOrigin.EXPLICIT_REQUEST


def test_dedupe_action_titles() -> None:
    items = dedupe_action_items(
        [
            ActionItemLLMResult(title="Ask for clarification", priority=Priority.LOW),
            ActionItemLLMResult(title=" ask for   clarification ", priority=Priority.MEDIUM),
            ActionItemLLMResult(title="Follow up with client", priority=Priority.LOW),
        ]
    )
    assert len(items) == 2


def test_short_subject_only_email_end_to_end(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    email = _email_row(
        organization=organization,
        mailbox=mailbox,
        subject="Quick question",
        body="",
    )
    db_session.add(email)
    db_session.commit()

    result = EmailIntelligenceService(
        db_session,
        provider=MockAIProvider(),
    ).classify_email(organization_id=organization.id, email_id=email.id)

    assert result.classification.requires_human_review is True
    assert float(result.classification.confidence) <= 0.35
    assert result.classification.commitment_detected is False
    for item in result.action_items:
        assert item.priority == result.classification.priority
        assert item.origin == ActionItemOrigin.AI_SUGGESTION


def test_duplicate_action_extraction_on_reprocess(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    email = _email_row(
        organization=organization,
        mailbox=mailbox,
        subject="Need estimate",
        body="Please provide a quotation and timeline for the portal upgrade.",
    )
    db_session.add(email)
    db_session.commit()

    service = EmailIntelligenceService(db_session, provider=MockAIProvider())
    first = service.classify_email(organization_id=organization.id, email_id=email.id)
    second = service.classify_email(
        organization_id=organization.id,
        email_id=email.id,
        force=True,
    )

    repo = ActionItemRepository(db_session)
    current = repo.list_for_org(organization.id, email_id=email.id, current_only=True)
    all_rows = repo.list_for_org(
        organization.id,
        email_id=email.id,
        current_only=False,
        limit=100,
    )

    assert first.action_items
    assert second.action_items
    assert len(current) == len(second.action_items)
    assert len(current) <= len(all_rows)
    # Only one current row per normalized title.
    titles = [" ".join(i.title.lower().split()) for i in current]
    assert len(titles) == len(set(titles))


def test_human_correction_preserves_original_ai_prediction(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
    user: User,
) -> None:
    email = _email_row(
        organization=organization,
        mailbox=mailbox,
        subject="Ambiguous note",
        body="Not sure what this is about.",
    )
    db_session.add(email)
    db_session.commit()

    service = EmailIntelligenceService(db_session, provider=MockAIProvider())
    original = service.classify_email(
        organization_id=organization.id,
        email_id=email.id,
    ).classification

    updated = ClassificationService(db_session).apply_corrections(
        email_id=email.id,
        actor_user_id=user.id,
        updates={"category": EmailCategory.REQUIREMENT, "priority": Priority.HIGH},
        organization_id=organization.id,
    )
    db_session.flush()

    repo = ClassificationRepository(db_session)
    current = repo.get_current_for_email(email.id)
    assert current is not None
    assert current.id == updated.id
    assert current.model_name == "human-correction"
    assert current.category == EmailCategory.REQUIREMENT

    # Original AI row retained and no longer current.
    from sqlalchemy import select
    from app.models.email_classification import EmailClassification

    rows = list(
        db_session.scalars(
            select(EmailClassification).where(EmailClassification.email_id == email.id)
        ).all()
    )
    ai_rows = [r for r in rows if r.model_name != "human-correction"]
    assert any(r.id == original.id for r in ai_rows)
    original_row = next(r for r in ai_rows if r.id == original.id)
    assert original_row.is_current is False
    assert original_row.category == original.category
    assert original_row.priority == original.priority
    assert original_row.summary == original.summary
