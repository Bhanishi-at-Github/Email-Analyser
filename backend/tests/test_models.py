"""Unit tests for core database models and relationships."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.classification_correction import ClassificationCorrection
from app.models.email import Email
from app.models.email_classification import EmailClassification
from app.models.email_conversation import EmailConversation
from app.models.enums import (
    EmailCategory,
    IngestionStatus,
    Priority,
    Sentiment,
    UserRole,
)
from app.models.mailbox import Mailbox
from app.models.organization import Organization
from app.models.user import User


def test_organization_user_mailbox_relationships(
    db_session: Session,
    organization: Organization,
    user: User,
    mailbox: Mailbox,
) -> None:
    db_session.refresh(organization)
    assert organization.name == "Certainty Infotech"
    assert user.organization_id == organization.id
    assert mailbox.organization_id == organization.id
    assert user.role == UserRole.LEAD
    assert mailbox.mailbox_address == "bhanishi.sharma@certaintyinfotech.com"
    assert len(organization.users) == 1
    assert len(organization.mailboxes) == 1


def test_email_conversation_unique_per_mailbox(
    db_session: Session,
    mailbox: Mailbox,
) -> None:
    first = EmailConversation(
        mailbox_id=mailbox.id,
        external_conversation_id="conv-1",
        subject_normalized="hello",
    )
    db_session.add(first)
    db_session.flush()

    duplicate = EmailConversation(
        mailbox_id=mailbox.id,
        external_conversation_id="conv-1",
        subject_normalized="hello again",
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_email_and_classification_persist(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    conversation = EmailConversation(
        mailbox_id=mailbox.id,
        external_conversation_id="conv-abc",
        subject_normalized="status update",
    )
    db_session.add(conversation)
    db_session.flush()

    email = Email(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        conversation_id=conversation.id,
        external_message_id="msg-001",
        graph_message_id="graph-msg-001",
        internet_message_id="<msg-001@example.com>",
        from_address="client@example.com",
        from_name="Client",
        to_recipients=[{"address": "bhanishi.sharma@certaintyinfotech.com"}],
        cc_recipients=[],
        subject="Status update",
        received_at=datetime(2025, 11, 28, 10, 0, tzinfo=timezone.utc),
        body_text="Please review the latest shipment status.",
        body_preview="Please review the latest shipment status.",
        has_attachments=False,
        ingestion_status=IngestionStatus.RECEIVED,
    )
    db_session.add(email)
    db_session.flush()

    classification = EmailClassification(
        email_id=email.id,
        model_provider="stub",
        model_name="none",
        prompt_version="email-classifier-v1",
        category=EmailCategory.GENERAL_COMMUNICATION,
        priority=Priority.MEDIUM,
        sentiment=Sentiment.NEUTRAL,
        summary="Client asked for a shipment status review.",
        response_required=True,
        action_required=False,
        client_name=None,
        project_name=None,
        deadline_at=None,
        deadline_source_text=None,
        suggested_actions=["Acknowledge receipt"],
        confidence=Decimal("0.820"),
        requires_human_review=True,
        raw_output={"category": "general_communication"},
        is_current=True,
    )
    db_session.add(classification)
    db_session.flush()

    assert email.id is not None
    assert email.ingestion_status == IngestionStatus.RECEIVED
    assert classification.email_id == email.id
    assert classification.requires_human_review is True
    assert float(classification.confidence) == pytest.approx(0.82)


def test_classification_correction_audit(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
    user: User,
) -> None:
    email = Email(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        external_message_id="msg-audit-1",
        from_address="client@example.com",
        to_recipients=[],
        cc_recipients=[],
        subject="Bug in checkout",
        received_at=datetime(2025, 11, 28, 11, 0, tzinfo=timezone.utc),
        body_text="Checkout fails on payment.",
        ingestion_status=IngestionStatus.PROCESSED,
    )
    db_session.add(email)
    db_session.flush()

    correction = ClassificationCorrection(
        email_id=email.id,
        actor_user_id=user.id,
        field_name="category",
        old_value="general_communication",
        new_value="bug_report",
    )
    db_session.add(correction)
    db_session.flush()

    assert correction.actor_user_id == user.id
    assert correction.old_value == "general_communication"
    assert correction.new_value == "bug_report"
    assert correction.created_at is not None
