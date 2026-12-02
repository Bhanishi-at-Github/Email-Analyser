"""Tests for email deduplication on external and graph message IDs."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.email import Email
from app.models.enums import EmailCategory, Priority, Sentiment
from app.models.mailbox import Mailbox
from app.models.organization import Organization
from app.models.user import User
from app.repositories.classification import ClassificationRepository
from app.repositories.email import EmailRepository
from app.schemas.classification import ClassificationCreate
from app.schemas.email import EmailCreate
from app.services.classification import ClassificationService
from app.services.email_ingestion import EmailIngestionService


def _email_payload(
    *,
    organization_id,
    mailbox_id,
    external_message_id: str = "imap-uid-100",
    graph_message_id: str | None = None,
) -> EmailCreate:
    return EmailCreate(
        organization_id=organization_id,
        mailbox_id=mailbox_id,
        external_message_id=external_message_id,
        graph_message_id=graph_message_id,
        internet_message_id="<imap-uid-100@example.com>",
        from_address="client@example.com",
        from_name="Client",
        to_recipients=[{"address": "bhanishi.sharma@certaintyinfotech.com"}],
        cc_recipients=[],
        subject="Need estimate for portal upgrade",
        received_at=datetime(2025, 11, 28, 9, 30, tzinfo=timezone.utc),
        body_text="Can you estimate the portal upgrade?",
        body_preview="Can you estimate the portal upgrade?",
        has_attachments=False,
    )


def test_unique_constraint_rejects_duplicate_external_message(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    repo = EmailRepository(db_session)
    payload = _email_payload(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
    )
    repo.create(payload)

    with pytest.raises(IntegrityError):
        repo.create(payload)


def test_create_if_absent_returns_existing_without_duplicate(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    repo = EmailRepository(db_session)
    payload = _email_payload(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        external_message_id="imap-uid-200",
        graph_message_id="graph-200",
    )

    first, created_first = repo.create_if_absent(payload)
    second, created_second = repo.create_if_absent(payload)

    assert created_first is True
    assert created_second is False
    assert first.id == second.id

    count = db_session.scalar(
        select(func.count())
        .select_from(Email)
        .where(Email.external_message_id == "imap-uid-200")
    )
    assert count == 1


def test_graph_message_id_dedup_when_external_differs(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    repo = EmailRepository(db_session)
    first_payload = _email_payload(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        external_message_id="ext-a",
        graph_message_id="shared-graph",
    )
    second_payload = _email_payload(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        external_message_id="ext-b",
        graph_message_id="shared-graph",
    )

    first, created_first = repo.create_if_absent(first_payload)
    second, created_second = repo.create_if_absent(second_payload)

    assert created_first is True
    assert created_second is False
    assert first.id == second.id


def test_ingestion_service_is_idempotent(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    service = EmailIngestionService(db_session)
    payload = _email_payload(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        external_message_id="imap-uid-300",
    )

    first = service.ingest(payload, external_conversation_id="conv-300")
    second = service.ingest(payload, external_conversation_id="conv-300")

    assert first.created is True
    assert second.created is False
    assert first.email.id == second.email.id
    assert first.email.conversation_id is not None
    assert first.email.conversation_id == second.email.conversation_id


def test_same_external_message_id_allowed_in_different_mailboxes(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    other = Mailbox(
        organization_id=organization.id,
        mailbox_address="support@certaintyinfotech.com",
        display_name="Support Inbox",
    )
    db_session.add(other)
    db_session.flush()

    service = EmailIngestionService(db_session)
    shared_id = "shared-external-id-1"

    a = service.ingest(
        _email_payload(
            organization_id=organization.id,
            mailbox_id=mailbox.id,
            external_message_id=shared_id,
        )
    )
    b = service.ingest(
        _email_payload(
            organization_id=organization.id,
            mailbox_id=other.id,
            external_message_id=shared_id,
        )
    )

    assert a.created is True
    assert b.created is True
    assert a.email.id != b.email.id


def test_classification_correction_keeps_original_and_audits(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
    user: User,
) -> None:
    ingestion = EmailIngestionService(db_session)
    result = ingestion.ingest(
        _email_payload(
            organization_id=organization.id,
            mailbox_id=mailbox.id,
            external_message_id="imap-uid-400",
        )
    )

    classification_service = ClassificationService(db_session)
    original = classification_service.store_classification(
        ClassificationCreate(
            email_id=result.email.id,
            model_provider="stub",
            model_name="none",
            prompt_version="email-classifier-v1",
            category=EmailCategory.GENERAL_COMMUNICATION,
            priority=Priority.LOW,
            sentiment=Sentiment.NEUTRAL,
            summary="Estimate request for portal upgrade.",
            response_required=True,
            action_required=True,
            confidence=Decimal("0.700"),
            requires_human_review=True,
            raw_output={"category": "general_communication"},
        ),
        organization_id=organization.id,
    )
    assert original.requires_human_review is True

    updated = classification_service.apply_corrections(
        email_id=result.email.id,
        actor_user_id=user.id,
        updates={
            "category": EmailCategory.ESTIMATION,
            "priority": Priority.MEDIUM,
        },
        organization_id=organization.id,
    )

    assert updated.category == EmailCategory.ESTIMATION
    assert updated.priority == Priority.MEDIUM
    assert updated.is_current is True

    repo = ClassificationRepository(db_session)
    corrections = repo.list_corrections_for_email(result.email.id)
    assert len(corrections) == 2

    current = repo.get_current_for_email(result.email.id)
    assert current is not None
    assert current.id == updated.id
