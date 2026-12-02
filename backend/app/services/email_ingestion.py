"""Idempotent email ingestion service (mock/synthetic only in Phase 1)."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.repositories.email import EmailRepository
from app.repositories.mailbox import MailboxRepository
from app.schemas.email import EmailCreate, EmailRead, IngestEmailResult, MockEmailIngestRequest


class EmailIngestionService:
    """Persist emails once per mailbox + external/graph message identity."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._emails = EmailRepository(session)
        self._mailboxes = MailboxRepository(session)

    def ingest(
        self,
        payload: EmailCreate,
        *,
        external_conversation_id: str | None = None,
        actor_user_id: UUID | None = None,
    ) -> IngestEmailResult:
        mailbox = self._mailboxes.get_by_id(payload.mailbox_id)
        if mailbox is None:
            raise ValueError(f"Mailbox {payload.mailbox_id} not found")
        if mailbox.organization_id != payload.organization_id:
            raise ValueError("Mailbox does not belong to the given organization")

        create_payload = payload
        if external_conversation_id and payload.conversation_id is None:
            conversation = self._emails.get_or_create_conversation(
                mailbox_id=payload.mailbox_id,
                external_conversation_id=external_conversation_id,
                subject_normalized=payload.subject.strip().lower() or None,
            )
            create_payload = payload.model_copy(
                update={"conversation_id": conversation.id}
            )

        email, created = self._emails.create_if_absent(create_payload)
        if created:
            self._session.add(
                AuditLog(
                    organization_id=payload.organization_id,
                    actor_user_id=actor_user_id,
                    action="email.ingested",
                    entity_type="email",
                    entity_id=email.id,
                    metadata_json={
                        "mailbox_id": str(payload.mailbox_id),
                        "external_message_id": payload.external_message_id,
                        "graph_message_id": payload.graph_message_id,
                        "synthetic": True,
                    },
                )
            )
            self._session.flush()

        return IngestEmailResult(email=EmailRead.model_validate(email), created=created)

    def ingest_mock(
        self,
        *,
        organization_id: UUID,
        payload: MockEmailIngestRequest,
        actor_user_id: UUID | None = None,
    ) -> IngestEmailResult:
        """Ingest synthetic email data only — never opens a live mailbox."""
        received_at = payload.received_at or datetime.now(timezone.utc)
        preview = payload.body_preview
        if preview is None:
            preview = payload.body_text[:512]

        create_payload = EmailCreate(
            organization_id=organization_id,
            mailbox_id=payload.mailbox_id,
            client_id=payload.client_id,
            project_id=payload.project_id,
            folder_name="INBOX",
            external_message_id=payload.external_message_id,
            graph_message_id=payload.graph_message_id,
            internet_message_id=payload.internet_message_id,
            from_address=str(payload.from_address),
            from_name=payload.from_name,
            to_recipients=payload.to_recipients,
            cc_recipients=payload.cc_recipients,
            subject=payload.subject,
            received_at=received_at,
            body_text=payload.body_text,
            body_preview=preview,
            has_attachments=payload.has_attachments,
            attachments_metadata=[],
        )
        return self.ingest(
            create_payload,
            external_conversation_id=payload.external_conversation_id,
            actor_user_id=actor_user_id,
        )

    def find_existing(
        self,
        *,
        mailbox_id: UUID,
        external_message_id: str,
    ) -> EmailRead | None:
        email = self._emails.get_by_external_message_id(
            mailbox_id=mailbox_id,
            external_message_id=external_message_id,
        )
        if email is None:
            return None
        return EmailRead.model_validate(email)
