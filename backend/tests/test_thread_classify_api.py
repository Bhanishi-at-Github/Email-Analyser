"""Regression tests for thread classification vs thread intelligence fetch."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.mock_provider import MockAIProvider
from app.models.email import Email
from app.models.email_conversation import EmailConversation
from app.models.enums import IngestionStatus
from app.models.mailbox import Mailbox
from app.models.organization import Organization
from app.repositories.ai import ThreadIntelligenceRepository
from app.routes import ai as ai_routes
from app.services.email_intelligence import EmailIntelligenceService


def _seed_thread(
    db_session: Session,
    *,
    organization: Organization,
    mailbox: Mailbox,
    body: str = "Please revert the User TAB to the previous view as soon as possible.",
) -> tuple[EmailConversation, Email]:
    conversation = EmailConversation(
        mailbox_id=mailbox.id,
        external_conversation_id=f"thread-{uuid4()}",
        subject_normalized="user tab - please shift back to old view",
    )
    db_session.add(conversation)
    db_session.flush()

    email = Email(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        conversation_id=conversation.id,
        external_message_id=f"ext-{uuid4()}",
        from_address="client@example.com",
        to_recipients=[{"address": mailbox.mailbox_address}],
        cc_recipients=[],
        subject="User TAB - Please shift back to old view ..",
        received_at=datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc),
        body_text=body,
        body_preview=body[:100],
        has_attachments=False,
        ingestion_status=IngestionStatus.PROCESSED,
    )
    db_session.add(email)
    db_session.commit()
    return conversation, email


@pytest.fixture()
def mock_ai(monkeypatch: pytest.MonkeyPatch) -> MockAIProvider:
    provider = MockAIProvider()
    monkeypatch.setattr(ai_routes, "get_ai_provider", lambda _settings=None: provider)
    return provider


def test_post_classify_creates_intelligence_when_missing(
    api_client: TestClient,
    org_headers: dict[str, str],
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
    mock_ai: MockAIProvider,
) -> None:
    conversation, _email = _seed_thread(
        db_session, organization=organization, mailbox=mailbox
    )

    # GET before classify: conversation exists, intelligence missing → 409 (not 404).
    pre = api_client.get(f"/api/ai/threads/{conversation.id}", headers=org_headers)
    assert pre.status_code == 409
    assert "not been generated" in pre.json()["detail"]

    response = api_client.post(
        f"/api/ai/classify/thread/{conversation.id}",
        headers=org_headers,
        json={"force": False, "extract_action_items": True},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["skipped"] is False
    assert body["intelligence"]["conversation_id"] == str(conversation.id)
    assert body["intelligence"]["organization_id"] == str(organization.id)
    assert body["intelligence"]["is_current"] is True
    assert body["intelligence"]["overall_summary"]

    # All emails in the conversation were available to the provider.
    assert mock_ai.calls
    assert "UNTRUSTED_THREAD" in mock_ai.calls[-1]["user"] or "UNTRUSTED_EMAIL" in mock_ai.calls[0]["user"]

    fetched = api_client.get(f"/api/ai/threads/{conversation.id}", headers=org_headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["intelligence"]["id"]


def test_post_classify_skips_when_current_exists(
    api_client: TestClient,
    org_headers: dict[str, str],
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
    mock_ai: MockAIProvider,
) -> None:
    conversation, _email = _seed_thread(
        db_session, organization=organization, mailbox=mailbox
    )
    first = api_client.post(
        f"/api/ai/classify/thread/{conversation.id}",
        headers=org_headers,
        json={"force": False},
    )
    assert first.status_code == 200
    second = api_client.post(
        f"/api/ai/classify/thread/{conversation.id}",
        headers=org_headers,
        json={"force": False},
    )
    assert second.status_code == 200
    assert second.json()["skipped"] is True
    assert second.json()["intelligence"]["id"] == first.json()["intelligence"]["id"]


def test_force_reprocess_supersedes_previous_current(
    api_client: TestClient,
    org_headers: dict[str, str],
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
    mock_ai: MockAIProvider,
) -> None:
    conversation, _email = _seed_thread(
        db_session, organization=organization, mailbox=mailbox
    )
    first = api_client.post(
        f"/api/ai/classify/thread/{conversation.id}",
        headers=org_headers,
        json={"force": False},
    )
    assert first.status_code == 200
    first_id = first.json()["intelligence"]["id"]

    forced = api_client.post(
        f"/api/ai/classify/thread/{conversation.id}",
        headers=org_headers,
        json={"force": True},
    )
    assert forced.status_code == 200
    assert forced.json()["skipped"] is False
    new_id = forced.json()["intelligence"]["id"]
    assert new_id != first_id

    repo = ThreadIntelligenceRepository(db_session)
    current = repo.get_current(conversation.id)
    assert current is not None
    assert str(current.id) == new_id
    assert current.is_current is True

    # No duplicate current rows.
    from sqlalchemy import select, func
    from app.models.thread_intelligence import ThreadIntelligence

    current_count = db_session.scalar(
        select(func.count())
        .select_from(ThreadIntelligence)
        .where(
            ThreadIntelligence.conversation_id == conversation.id,
            ThreadIntelligence.is_current.is_(True),
        )
    )
    assert current_count == 1


def test_missing_conversation_returns_404(
    api_client: TestClient,
    org_headers: dict[str, str],
    mock_ai: MockAIProvider,
) -> None:
    missing = uuid4()
    response = api_client.post(
        f"/api/ai/classify/thread/{missing}",
        headers=org_headers,
        json={"force": True},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Thread not found"

    get_response = api_client.get(f"/api/ai/threads/{missing}", headers=org_headers)
    assert get_response.status_code == 404
    assert get_response.json()["detail"] == "Thread not found"


def test_wrong_organization_returns_404(
    api_client: TestClient,
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
    mock_ai: MockAIProvider,
) -> None:
    conversation, _email = _seed_thread(
        db_session, organization=organization, mailbox=mailbox
    )
    other = Organization(name="Other Org")
    db_session.add(other)
    db_session.commit()

    response = api_client.post(
        f"/api/ai/classify/thread/{conversation.id}",
        headers={"X-Organization-Id": str(other.id)},
        json={"force": True},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Thread not found"


def test_service_processes_all_emails_in_conversation(
    db_session: Session,
    organization: Organization,
    mailbox: Mailbox,
) -> None:
    conversation = EmailConversation(
        mailbox_id=mailbox.id,
        external_conversation_id=f"thread-{uuid4()}",
        subject_normalized="multi message thread",
    )
    db_session.add(conversation)
    db_session.flush()

    first = Email(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        conversation_id=conversation.id,
        external_message_id=f"ext-{uuid4()}",
        from_address="client@example.com",
        to_recipients=[],
        cc_recipients=[],
        subject="Bug in checkout",
        received_at=datetime(2026, 10, 1, 10, 0, tzinfo=timezone.utc),
        body_text="The checkout page crashes for every user after payment submit.",
        ingestion_status=IngestionStatus.PROCESSED,
    )
    second = Email(
        organization_id=organization.id,
        mailbox_id=mailbox.id,
        conversation_id=conversation.id,
        external_message_id=f"ext-{uuid4()}",
        from_address="client@example.com",
        to_recipients=[],
        cc_recipients=[],
        subject="Re: Bug in checkout",
        received_at=datetime(2026, 10, 1, 11, 0, tzinfo=timezone.utc),
        body_text="Thanks for looking. Still waiting on a fix.",
        ingestion_status=IngestionStatus.PROCESSED,
    )
    db_session.add_all([first, second])
    db_session.commit()

    provider = MockAIProvider()
    result = EmailIntelligenceService(db_session, provider=provider).analyze_thread(
        organization_id=organization.id,
        conversation_id=conversation.id,
        force=True,
    )
    assert result.skipped is False
    assert result.intelligence.conversation_id == conversation.id
    # Provider received multi-message thread context.
    thread_calls = [c for c in provider.calls if "message 2" in c["user"] or "--- message 2 ---" in c["user"]]
    assert thread_calls, "expected full thread payload with both messages"
