"""Phase 5B guard, review, action-item, and synthetic-evaluation tests."""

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
from app.constants import (
    EMAIL_CLASSIFIER_PROMPT_VERSION,
    HUMAN_ACTION_EDIT_MODEL,
    PREVIOUS_EMAIL_CLASSIFIER_PROMPT_VERSION,
)
from app.evaluation.score import guard_case, score_cases
from app.evaluation.synthetic_cases import synthetic_cases
from app.models.email import Email
from app.models.email_conversation import EmailConversation
from app.models.enums import (
    ActionItemOrigin,
    ActionItemStatus,
    EmailCategory,
    IngestionStatus,
    Priority,
    Sentiment,
)
from app.models.mailbox import Mailbox
from app.models.organization import Organization
from app.repositories.ai import ActionItemRepository
from app.services.ai_guards import (
    apply_action_item_guards,
    apply_classification_guards,
    dedupe_action_items,
    non_actionable_reason,
    normalize_action_title,
    resolve_requires_human_review,
)
from app.services.email_intelligence import EmailIntelligenceService


def _parsed(**overrides: object) -> EmailClassificationLLMResult:
    base = dict(
        category=EmailCategory.GENERAL_COMMUNICATION,
        priority=Priority.LOW,
        sentiment=Sentiment.NEUTRAL,
        summary="Synthetic summary for a guard test.",
        confidence=Decimal("0.93"),
        requires_human_review=False,
        response_required=True,
        action_required=True,
    )
    base.update(overrides)
    return EmailClassificationLLMResult(**base)  # type: ignore[arg-type]


def _email(
    *,
    organization: Organization,
    mailbox: Mailbox,
    subject: str,
    body: str,
    conversation_id=None,
) -> Email:
    return Email(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        conversation_id=conversation_id,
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


def test_prompt_version_moves_to_v4_without_dropping_history() -> None:
    assert EMAIL_CLASSIFIER_PROMPT_VERSION == "email-classifier-v4"
    assert PREVIOUS_EMAIL_CLASSIFIER_PROMPT_VERSION == "email-classifier-v3"


def test_informational_messages_clear_response_and_action_flags() -> None:
    samples = {
        "acknowledgement": "Thanks for the update. Received and noted.",
        "fyi": "FYI, the release notes are attached. No reply needed.",
        "automated_notification": (
            "This is an automated notification from the build system. Do not reply."
        ),
        "completed_request": (
            "The duplicate column issue has been fixed and this request is closed."
        ),
        "status_update": "Status update: last night's deployment succeeded.",
    }
    for reason, body in samples.items():
        guarded = apply_classification_guards(
            _parsed(confidence=Decimal("0.93")),
            subject="Update",
            body_text=body,
        )
        assert non_actionable_reason(f"Update\n{body}") == reason
        assert guarded.response_required is False
        assert guarded.action_required is False
        assert guarded.confidence == Decimal("0.93")
        assert guarded.requires_human_review is False


def test_polite_indirect_and_mixed_requests_stay_actionable() -> None:
    bodies = [
        "Would you mind reviewing the order totals when you have a moment?",
        "It would help if someone could check the duplicate quantity columns.",
        "Thanks for the update. Please send the corrected invoice when you can.",
        "Could you provide an effort estimate for the price survey tab?",
    ]
    for body in bodies:
        guarded = apply_classification_guards(
            _parsed(
                response_required=False,
                action_required=False,
                confidence=Decimal("0.86"),
                priority=Priority.MEDIUM,
            ),
            subject="Request",
            body_text=body,
        )
        assert guarded.response_required is True
        assert guarded.action_required is True
        assert guarded.confidence == Decimal("0.86")


def test_question_without_a_task_needs_a_reply_only() -> None:
    guarded = apply_classification_guards(
        _parsed(priority=Priority.MEDIUM, confidence=Decimal("0.84")),
        subject="Invoice",
        body_text="Any update on the invoice you mentioned yesterday?",
    )
    assert guarded.response_required is True
    assert guarded.action_required is False


def test_review_stays_at_0_90_and_never_clears_a_true_flag() -> None:
    kept = resolve_requires_human_review(
        model_requires_review=True,
        confidence=Decimal("0.97"),
        category=EmailCategory.GENERAL_COMMUNICATION,
        priority=Priority.LOW,
        insufficient=False,
    )
    assert kept is True

    below = resolve_requires_human_review(
        model_requires_review=False,
        confidence=Decimal("0.89"),
        category=EmailCategory.GENERAL_COMMUNICATION,
        priority=Priority.LOW,
        insufficient=False,
    )
    assert below is True

    clear_high = resolve_requires_human_review(
        model_requires_review=False,
        confidence=Decimal("0.90"),
        category=EmailCategory.GENERAL_COMMUNICATION,
        priority=Priority.LOW,
        insufficient=False,
    )
    assert clear_high is False

    critical = apply_classification_guards(
        _parsed(
            category=EmailCategory.ESCALATION,
            priority=Priority.CRITICAL,
            confidence=Decimal("0.96"),
            requires_human_review=False,
            response_required=False,
            action_required=False,
        ),
        subject="Production is down",
        body_text=(
            "Please escalate this to your manager. Production is down for all stores."
        ),
    )
    assert critical.confidence == Decimal("0.96")
    assert critical.requires_human_review is True
    assert critical.response_required is True


def test_thin_email_caps_confidence_without_raising_it() -> None:
    guarded = apply_classification_guards(
        _parsed(confidence=Decimal("0.20"), requires_human_review=False),
        subject="Hi",
        body_text="Thoughts?",
    )
    assert guarded.confidence == Decimal("0.20")
    assert guarded.requires_human_review is True


def test_punctuation_and_explicit_origin_dedupe() -> None:
    items = dedupe_action_items(
        [
            ActionItemLLMResult(
                title="Ensure category filter.",
                origin=ActionItemOrigin.AI_SUGGESTION,
                priority=Priority.LOW,
            ),
            ActionItemLLMResult(
                title="ensure category filter",
                origin=ActionItemOrigin.EXPLICIT_REQUEST,
                priority=Priority.MEDIUM,
            ),
        ]
    )
    assert len(items) == 1
    assert items[0].origin == ActionItemOrigin.EXPLICIT_REQUEST
    assert normalize_action_title("Ensure category filter.") == normalize_action_title(
        "ensure category filter"
    )


def test_ungrounded_owner_and_deadline_are_cleared() -> None:
    parsed = ActionItemsLLMResult(
        action_items=[
            ActionItemLLMResult(
                title="Please send the logs",
                assigned_owner="Priya Shah",
                due_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
                origin=ActionItemOrigin.EXPLICIT_REQUEST,
                priority=Priority.HIGH,
            )
        ]
    )
    cleared = apply_action_item_guards(
        parsed,
        classification_priority=Priority.MEDIUM,
        subject="Logs",
        body_text="Please send the logs when you can.",
        insufficient=False,
    )
    assert cleared.action_items[0].assigned_owner is None
    assert cleared.action_items[0].due_at is None
    assert cleared.action_items[0].origin == ActionItemOrigin.EXPLICIT_REQUEST

    grounded = apply_action_item_guards(
        parsed,
        classification_priority=Priority.MEDIUM,
        subject="Logs",
        body_text="Please send the logs by 2026-12-01. Priya Shah asked for them.",
        insufficient=False,
    )
    assert grounded.action_items[0].assigned_owner == "Priya Shah"
    assert grounded.action_items[0].due_at is not None


def test_informational_email_drops_action_items() -> None:
    parsed = ActionItemsLLMResult(
        action_items=[
            ActionItemLLMResult(title="Reply to the sender", priority=Priority.LOW)
        ]
    )
    guarded = apply_action_item_guards(
        parsed,
        classification_priority=Priority.LOW,
        subject="Thanks",
        body_text="Thanks for the update. Received and noted.",
        insufficient=False,
    )
    assert guarded.action_items == []


def test_human_edit_is_kept_when_the_email_is_reprocessed(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    email = _email(
        organization=organization,
        mailbox=mailbox,
        subject="Need estimate",
        body="Please provide a quotation and timeline for the portal upgrade.",
    )
    db_session.add(email)
    db_session.commit()

    service = EmailIntelligenceService(db_session, provider=MockAIProvider())
    first = service.classify_email(organization_id=organization.id, email_id=email.id)
    repo = ActionItemRepository(db_session)
    original = repo.get(first.action_items[0].id, organization.id)
    assert original is not None
    edited = repo.apply_human_edit(
        original,
        {"assigned_owner": "Alex", "status": ActionItemStatus.COMPLETED},
    )
    db_session.commit()

    service.classify_email(
        organization_id=organization.id,
        email_id=email.id,
        force=True,
    )
    current = repo.list_for_org(organization.id, email_id=email.id, current_only=True)
    history = repo.list_for_org(
        organization.id,
        email_id=email.id,
        current_only=False,
        limit=20,
    )
    assert len(current) == 1
    assert current[0].id == edited.id
    assert current[0].model_name == HUMAN_ACTION_EDIT_MODEL
    assert current[0].assigned_owner == "Alex"
    assert current[0].status == ActionItemStatus.COMPLETED
    assert any(row.is_current is False for row in history)


def test_thread_reextraction_collapses_duplicate_titles(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    conversation = EmailConversation(
        mailbox_id=mailbox.id,
        external_conversation_id=f"thread-{uuid4()}",
        subject_normalized="checkout defect",
    )
    db_session.add(conversation)
    db_session.flush()
    older = _email(
        organization=organization,
        mailbox=mailbox,
        conversation_id=conversation.id,
        subject="Checkout bug",
        body="Checkout fails with an error on payment. Please investigate the payment error.",
    )
    newer = _email(
        organization=organization,
        mailbox=mailbox,
        conversation_id=conversation.id,
        subject="Re: Checkout bug",
        body="The checkout error is still happening on refresh. Please investigate it.",
    )
    newer.received_at = datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc)
    db_session.add_all([older, newer])
    db_session.commit()

    service = EmailIntelligenceService(db_session, provider=MockAIProvider())
    first = service.classify_email(organization_id=organization.id, email_id=older.id)
    repo = ActionItemRepository(db_session)
    # A second current row with the same normalized title simulates the old duplicate.
    repo.create(
        organization_id=organization.id,
        email_id=newer.id,
        conversation_id=conversation.id,
        title="Handle bug report",
        description=None,
        assigned_owner=None,
        due_at=None,
        priority=Priority.HIGH,
        status=ActionItemStatus.OPEN,
        origin=ActionItemOrigin.AI_SUGGESTION,
        client_facing=False,
        follow_up_required=False,
        model_provider="mock",
        model_name="mock-heuristic-v1",
        prompt_version="action-items-v1",
        is_current=True,
    )
    db_session.commit()
    before = repo.list_for_org(
        organization.id,
        conversation_id=conversation.id,
        current_only=True,
        limit=20,
    )
    assert len(before) == 2

    edited = repo.apply_human_edit(
        repo.get(first.action_items[0].id, organization.id),  # type: ignore[arg-type]
        {"assigned_owner": "Alex"},
    )
    db_session.commit()

    service.analyze_thread(
        organization_id=organization.id,
        conversation_id=conversation.id,
        force=True,
    )
    after = repo.list_for_org(
        organization.id,
        conversation_id=conversation.id,
        current_only=True,
        limit=20,
    )
    assert len(after) == 1
    assert after[0].id == edited.id
    assert after[0].model_name == HUMAN_ACTION_EDIT_MODEL
    assert after[0].assigned_owner == "Alex"
    retained = repo.list_for_org(
        organization.id,
        conversation_id=conversation.id,
        current_only=False,
        limit=20,
    )
    assert any(row.is_current is False and row.email_id == newer.id for row in retained)


def _suggestion(title: str) -> ActionItemsLLMResult:
    return ActionItemsLLMResult(
        action_items=[
            ActionItemLLMResult(
                title=title,
                origin=ActionItemOrigin.AI_SUGGESTION,
                priority=Priority.MEDIUM,
            )
        ]
    )


def test_false_action_flag_drops_suggestion_but_keeps_explicit_request() -> None:
    suggestion = apply_action_item_guards(
        _suggestion("Confirm correct net weight for order 4455-R"),
        classification_priority=Priority.MEDIUM,
        subject="Wrong net weight",
        body_text=(
            "The net weight on order 4455-R is calculated incorrectly. "
            "It shows 12 kg instead of 10 kg."
        ),
        insufficient=False,
        action_required=False,
    )
    assert suggestion.action_items == []

    explicit = apply_action_item_guards(
        ActionItemsLLMResult(
            action_items=[
                ActionItemLLMResult(
                    title="Please send the corrected invoice",
                    origin=ActionItemOrigin.EXPLICIT_REQUEST,
                    priority=Priority.MEDIUM,
                )
            ]
        ),
        classification_priority=Priority.MEDIUM,
        subject="Corrected invoice",
        body_text="Thanks for the update. Please send the corrected invoice when you can.",
        insufficient=False,
        action_required=False,
    )
    assert len(explicit.action_items) == 1
    assert explicit.action_items[0].origin == ActionItemOrigin.EXPLICIT_REQUEST


def test_status_question_and_short_note_do_not_create_tasks() -> None:
    question = apply_action_item_guards(
        _suggestion("Provide invoice update"),
        classification_priority=Priority.MEDIUM,
        subject="Invoice",
        body_text="Any update on the invoice you mentioned yesterday?",
        insufficient=False,
        action_required=False,
    )
    assert question.action_items == []

    ping = apply_action_item_guards(
        _suggestion("Clarify request"),
        classification_priority=Priority.LOW,
        subject="Ping",
        body_text="Ping",
        insufficient=True,
        action_required=False,
    )
    assert ping.action_items == []


def test_status_question_is_a_reply_without_a_tracked_action() -> None:
    guarded = apply_classification_guards(
        _parsed(
            priority=Priority.MEDIUM,
            confidence=Decimal("0.88"),
            response_required=False,
            action_required=True,
        ),
        subject="Invoice approval",
        body_text="Can you tell me whether yesterday's invoice was approved?",
    )
    assert guarded.response_required is True
    assert guarded.action_required is False
    assert guarded.confidence == Decimal("0.88")


def test_synthetic_evaluation_report() -> None:
    report = score_cases(synthetic_cases())
    assert report["cases"] == 24
    assert report["category_correct"] == 23
    assert report["priority_correct"] == 23
    assert report["label_misses"] == [
        {
            "id": "ordinary_bug_called_escalation",
            "category": "escalation vs bug_report",
            "priority": "critical vs medium",
        }
    ]
    assert report["response_required"]["precision"] == 1
    assert report["response_required"]["false_positives"] == 0
    assert report["action_required"]["precision"] == 1
    assert report["action_required"]["false_positives"] == 0
    assert report["confidence"]["increased_by_guards"] == 0
    assert report["review"]["model_true_cleared"] == 0
    assert report["review"]["threshold"] == 0.90
    assert report["review"]["required"] > 0
    assert report["review"]["not_required"] > 0

    short = guard_case(next(case for case in synthetic_cases() if case["id"] == "short_ambiguous"))
    assert float(short.confidence) <= 0.35
    escalation = guard_case(
        next(case for case in synthetic_cases() if case["id"] == "critical_escalation")
    )
    assert float(escalation.confidence) == pytest.approx(0.96)
    assert escalation.requires_human_review is True
