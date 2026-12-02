"""Email and conversation persistence with organization scoping."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.email import Email
from app.models.email_conversation import EmailConversation
from app.models.email_recipient import EmailRecipient
from app.models.enums import IngestionStatus, RecipientType
from app.schemas.email import EmailCreate


class EmailRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(
        self,
        email_id: UUID,
        *,
        organization_id: UUID | None = None,
    ) -> Email | None:
        email = self._session.get(Email, email_id)
        if email is None:
            return None
        if organization_id is not None and email.organization_id != organization_id:
            return None
        return email

    def get_by_external_message_id(
        self,
        *,
        mailbox_id: UUID,
        external_message_id: str,
    ) -> Email | None:
        statement = select(Email).where(
            Email.mailbox_id == mailbox_id,
            Email.external_message_id == external_message_id,
        )
        return self._session.scalar(statement)

    def get_by_graph_message_id(
        self,
        *,
        mailbox_id: UUID,
        graph_message_id: str,
    ) -> Email | None:
        statement = select(Email).where(
            Email.mailbox_id == mailbox_id,
            Email.graph_message_id == graph_message_id,
        )
        return self._session.scalar(statement)

    def create(self, payload: EmailCreate) -> Email:
        email = Email(**payload.model_dump())
        self._session.add(email)
        self._session.flush()
        self._sync_recipients(email)
        return email

    def create_if_absent(self, payload: EmailCreate) -> tuple[Email, bool]:
        """
        Insert unless an idempotency key already matches.

        Checks external_message_id first, then optional graph_message_id.
        """
        existing = self.get_by_external_message_id(
            mailbox_id=payload.mailbox_id,
            external_message_id=payload.external_message_id,
        )
        if existing is not None:
            return existing, False

        if payload.graph_message_id:
            existing_graph = self.get_by_graph_message_id(
                mailbox_id=payload.mailbox_id,
                graph_message_id=payload.graph_message_id,
            )
            if existing_graph is not None:
                return existing_graph, False

        email = Email(**payload.model_dump())
        try:
            with self._session.begin_nested():
                self._session.add(email)
                self._session.flush()
                self._sync_recipients(email)
            return email, True
        except IntegrityError:
            existing = self.get_by_external_message_id(
                mailbox_id=payload.mailbox_id,
                external_message_id=payload.external_message_id,
            )
            if existing is None and payload.graph_message_id:
                existing = self.get_by_graph_message_id(
                    mailbox_id=payload.mailbox_id,
                    graph_message_id=payload.graph_message_id,
                )
            if existing is None:
                raise
            return existing, False

    def list_for_organization(
        self,
        organization_id: UUID,
        *,
        limit: int = 25,
        offset: int = 0,
    ) -> list[Email]:
        statement = (
            select(Email)
            .where(Email.organization_id == organization_id)
            .order_by(Email.received_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def update_ingestion_status(
        self,
        email: Email,
        status: IngestionStatus,
        *,
        error_code: str | None = None,
    ) -> Email:
        email.ingestion_status = status
        email.processing_error_code = error_code
        self._session.add(email)
        self._session.flush()
        return email

    def get_or_create_conversation(
        self,
        *,
        mailbox_id: UUID,
        external_conversation_id: str,
        subject_normalized: str | None = None,
    ) -> EmailConversation:
        statement = select(EmailConversation).where(
            EmailConversation.mailbox_id == mailbox_id,
            EmailConversation.external_conversation_id == external_conversation_id,
        )
        existing = self._session.scalar(statement)
        if existing is not None:
            return existing

        conversation = EmailConversation(
            mailbox_id=mailbox_id,
            external_conversation_id=external_conversation_id,
            subject_normalized=subject_normalized,
        )
        try:
            with self._session.begin_nested():
                self._session.add(conversation)
                self._session.flush()
            return conversation
        except IntegrityError:
            existing = self._session.scalar(statement)
            if existing is None:
                raise
            return existing

    def _sync_recipients(self, email: Email) -> None:
        rows: list[EmailRecipient] = []
        for item in email.to_recipients or []:
            address = (item.get("address") or "").strip()
            if not address:
                continue
            rows.append(
                EmailRecipient(
                    email_id=email.id,
                    recipient_type=RecipientType.TO,
                    address=address,
                    display_name=item.get("name"),
                )
            )
        for item in email.cc_recipients or []:
            address = (item.get("address") or "").strip()
            if not address:
                continue
            rows.append(
                EmailRecipient(
                    email_id=email.id,
                    recipient_type=RecipientType.CC,
                    address=address,
                    display_name=item.get("name"),
                )
            )
        for row in rows:
            self._session.add(row)
        if rows:
            self._session.flush()
