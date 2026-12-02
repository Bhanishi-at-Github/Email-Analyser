"""Phase 4 production batch processing tests."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.mock_provider import MockAIProvider
from app.ai.provider import AIProviderError
from app.models.email import Email
from app.models.email_classification import EmailClassification
from app.models.enums import (
    AiJobStatus,
    AiJobType,
    EmailCategory,
    IngestionStatus,
    Priority,
)
from app.models.mailbox import Mailbox
from app.models.organization import Organization
from app.models.user import User
from app.repositories.ai import AiJobRepository
from app.routes import ai as ai_routes
from app.services.batch_classification import BatchClassificationService
from app.services.classification import ClassificationService
from app.services.email_intelligence import HUMAN_CORRECTION_MODEL, EmailIntelligenceService


def _email(
    *,
    organization: Organization,
    mailbox: Mailbox,
    subject: str,
    body: str,
    external_message_id: str | None = None,
) -> Email:
    return Email(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        external_message_id=external_message_id or f"ext-{uuid4()}",
        from_address="client@example.com",
        to_recipients=[{"address": mailbox.mailbox_address}],
        cc_recipients=[],
        subject=subject,
        received_at=datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc),
        body_text=body,
        body_preview=body[:100],
        has_attachments=False,
        ingestion_status=IngestionStatus.PROCESSED,
    )


@pytest.fixture()
def mock_ai(monkeypatch: pytest.MonkeyPatch) -> MockAIProvider:
    provider = MockAIProvider()
    monkeypatch.setattr(ai_routes, "get_ai_provider", lambda _settings=None: provider)
    return provider


def test_empty_batch(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    result = BatchClassificationService(
        db_session,
        provider=MockAIProvider(),
        sleep_fn=lambda _s: None,
    ).start_batch(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        limit=10,
        analyze_threads=False,
    )
    assert result.total_count == 0
    assert result.status == AiJobStatus.COMPLETED
    assert result.completed_count == 0


def test_already_classified_excluded_by_default(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    email = _email(
        organization=organization,
        mailbox=mailbox,
        subject="Bug crash",
        body="The payment page crashes on submit for all users.",
    )
    db_session.add(email)
    db_session.commit()

    service = BatchClassificationService(
        db_session,
        provider=MockAIProvider(),
        sleep_fn=lambda _s: None,
    )
    first = service.start_batch(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        limit=5,
        analyze_threads=False,
    )
    assert first.completed_count == 1

    second = service.start_batch(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        limit=5,
        only_unclassified=True,
        analyze_threads=False,
    )
    assert second.total_count == 0


def test_partial_batch_failures_and_retry(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    good = _email(
        organization=organization,
        mailbox=mailbox,
        subject="Please provide estimate",
        body="Please provide a quotation and timeline for the upgrade.",
        external_message_id="good-1",
    )
    bad = _email(
        organization=organization,
        mailbox=mailbox,
        subject="Fail me",
        body="This one will fail intentionally during classification.",
        external_message_id="bad-1",
    )
    db_session.add_all([good, bad])
    db_session.commit()

    attempts = {"n": 0}

    def flaky(_system: str, user: str) -> dict[str, Any]:
        if "Fail me" in user or "will fail intentionally" in user:
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise AIProviderError("temporary", retryable=True)
        return MockAIProvider().complete_json(system=_system, user=user, schema_hint="category")

    service = BatchClassificationService(
        db_session,
        provider=MockAIProvider(override=flaky),
        sleep_fn=lambda _s: None,
    )
    first = service.start_batch(
        organization_id=organization.id,
        email_ids=[good.id, bad.id],
        force=True,
        only_unclassified=False,
        extract_action_items=False,
        analyze_threads=False,
    )
    assert first.completed_count >= 1
    assert first.failed_count >= 1
    assert first.failure_summary

    retried = service.retry_failed(
        organization_id=organization.id,
        batch_id=first.id,
        extract_action_items=False,
        analyze_threads=False,
    )
    assert retried.failed_count == 0
    assert str(bad.id) in (retried.completed_email_ids or [])


def test_rate_limit_recorded_as_retryable_failure(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    email = _email(
        organization=organization,
        mailbox=mailbox,
        subject="Rate limit",
        body="Please review this request when the provider recovers.",
    )
    db_session.add(email)
    db_session.commit()

    def limited(_system: str, _user: str) -> dict[str, Any]:
        raise AIProviderError("Groq rate limit (429)", retryable=True)

    result = BatchClassificationService(
        db_session,
        provider=MockAIProvider(override=limited),
        sleep_fn=lambda _s: None,
    ).start_batch(
        organization_id=organization.id,
        email_ids=[email.id],
        force=True,
        only_unclassified=False,
        extract_action_items=False,
        analyze_threads=False,
    )
    assert result.failed_count == 1
    assert result.failure_summary[0]["retryable"] is True


def test_interrupted_batch_resume(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    emails = [
        _email(
            organization=organization,
            mailbox=mailbox,
            subject=f"Bug {i}",
            body=f"Unexpected error number {i} on checkout.",
            external_message_id=f"resume-{i}",
        )
        for i in range(3)
    ]
    db_session.add_all(emails)
    db_session.commit()

    service = BatchClassificationService(
        db_session,
        provider=MockAIProvider(),
        sleep_fn=lambda _s: None,
        durable_progress=False,
    )
    # Simulate an interrupted run: first email completed, batch still processing.
    first_id = emails[0].id
    EmailIntelligenceService(db_session, provider=MockAIProvider()).classify_email(
        organization_id=organization.id,
        email_id=first_id,
        extract_action_items=False,
    )
    batch = AiJobRepository(db_session).create_batch(
        organization_id=organization.id,
        status=AiJobStatus.PROCESSING,
        force_reprocess=False,
        total_count=3,
        pending_count=2,
        processing_count=0,
        completed_count=1,
        failed_count=0,
        skipped_count=0,
        threads_processed_count=0,
        threads_failed_count=0,
        failure_summary=[],
        request_options={
            "force": False,
            "extract_action_items": False,
            "analyze_threads": False,
            "force_threads": False,
        },
        target_email_ids=[str(e.id) for e in emails],
        completed_email_ids=[str(first_id)],
        skipped_email_ids=[],
        model_provider="mock",
        model_name="mock-heuristic-v1",
        prompt_version="email-classifier-v2",
        started_at=datetime.now(timezone.utc),
    )
    db_session.flush()

    resumed = service.resume_batch(
        organization_id=organization.id,
        batch_id=batch.id,
        extract_action_items=False,
        analyze_threads=False,
    )
    assert resumed.status == AiJobStatus.COMPLETED
    assert len(resumed.completed_email_ids) + len(resumed.skipped_email_ids) == 3
    assert str(first_id) in resumed.completed_email_ids


def test_duplicate_prevention_and_concurrency_guard(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    email = _email(
        organization=organization,
        mailbox=mailbox,
        subject="Concurrent",
        body="Please investigate the concurrent processing guard carefully.",
    )
    db_session.add(email)
    db_session.commit()

    jobs = AiJobRepository(db_session)
    job = jobs.create_job(
        organization_id=organization.id,
        email_id=email.id,
        job_type=AiJobType.EMAIL_CLASSIFY,
        status=AiJobStatus.PENDING,
        prompt_version="email-classifier-v2",
        max_attempts=3,
    )
    jobs.mark_processing(job)
    assert jobs.find_processing_for_email(email.id, AiJobType.EMAIL_CLASSIFY) is not None

    result = BatchClassificationService(
        db_session,
        provider=MockAIProvider(),
        sleep_fn=lambda _s: None,
    ).start_batch(
        organization_id=organization.id,
        email_ids=[email.id],
        force=True,
        only_unclassified=False,
        extract_action_items=False,
        analyze_threads=False,
    )
    assert result.failed_count == 1
    assert "already in progress" in result.failure_summary[0]["error"]


def test_organization_isolation_for_batch_status(
    api_client: TestClient,
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
    mock_ai: MockAIProvider,
) -> None:
    email = _email(
        organization=organization,
        mailbox=mailbox,
        subject="Org isolation",
        body="Please confirm organization scoping for batch status endpoints.",
    )
    db_session.add(email)
    db_session.commit()

    other = Organization(name="Other Org")
    db_session.add(other)
    db_session.commit()

    created = api_client.post(
        "/api/ai/classify/batch",
        headers={"X-Organization-Id": str(organization.id)},
        json={
            "email_ids": [str(email.id)],
            "force": True,
            "only_unclassified": False,
            "limit": 1,
            "extract_action_items": False,
            "analyze_threads": False,
        },
    )
    assert created.status_code == 200, created.text
    batch_id = created.json()["id"]

    denied = api_client.get(
        f"/api/ai/classify/batch/{batch_id}",
        headers={"X-Organization-Id": str(other.id)},
    )
    assert denied.status_code == 404

    summary = api_client.get(
        f"/api/ai/classify/batch/{batch_id}/summary",
        headers={"X-Organization-Id": str(organization.id)},
    )
    assert summary.status_code == 200
    assert "failed_emails" in summary.json()


def test_human_correction_preserved_during_force_batch(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
    user: User,
) -> None:
    email = _email(
        organization=organization,
        mailbox=mailbox,
        subject="Needs human label",
        body="Ambiguous content that a human already corrected carefully.",
    )
    db_session.add(email)
    db_session.commit()

    EmailIntelligenceService(db_session, provider=MockAIProvider()).classify_email(
        organization_id=organization.id,
        email_id=email.id,
        extract_action_items=False,
    )
    ClassificationService(db_session).apply_corrections(
        email_id=email.id,
        actor_user_id=user.id,
        updates={"category": EmailCategory.REQUIREMENT, "priority": Priority.HIGH},
        organization_id=organization.id,
    )
    db_session.flush()

    result = BatchClassificationService(
        db_session,
        provider=MockAIProvider(),
        sleep_fn=lambda _s: None,
    ).start_batch(
        organization_id=organization.id,
        email_ids=[email.id],
        force=True,
        only_unclassified=False,
        extract_action_items=False,
        analyze_threads=False,
    )
    # Targeted out of force selection OR skipped as human correction.
    assert result.total_count in {0, 1}
    if result.total_count == 1:
        assert result.skipped_count == 1

    from sqlalchemy import select

    current = db_session.scalar(
        select(EmailClassification).where(
            EmailClassification.email_id == email.id,
            EmailClassification.is_current.is_(True),
        )
    )
    assert current is not None
    assert current.model_name == HUMAN_CORRECTION_MODEL
    assert current.category == EmailCategory.REQUIREMENT
    assert current.priority == Priority.HIGH
