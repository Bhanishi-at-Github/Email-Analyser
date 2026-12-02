"""Persist IMAP messages idempotently and thread conversations by Message-ID."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.integrations.zoho.email_parser import (
    ParsedEmail,
    conversation_root_id,
)
from app.models.email import Email
from app.models.email_conversation import EmailConversation
from app.models.email_recipient import EmailRecipient
from app.models.enums import IngestionStatus, RecipientType


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def build_external_message_id(
    *,
    folder_name: str,
    uid_validity: int,
    external_uid: int,
) -> str:
    return f"imap:{folder_name}:{uid_validity}:{external_uid}"


class ImapIngestionService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_imap_identity(
        self,
        *,
        mailbox_id: UUID,
        folder_name: str,
        uid_validity: int,
        external_uid: int,
    ) -> Email | None:
        statement = select(Email).where(
            Email.mailbox_id == mailbox_id,
            Email.folder_name == folder_name,
            Email.uid_validity == uid_validity,
            Email.external_uid == external_uid,
        )
        return self._session.scalar(statement)

    def find_by_internet_message_id(
        self,
        *,
        mailbox_id: UUID,
        internet_message_id: str,
    ) -> Email | None:
        statement = select(Email).where(
            Email.mailbox_id == mailbox_id,
            Email.internet_message_id == internet_message_id,
        )
        return self._session.scalar(statement)

    def resolve_conversation(
        self,
        *,
        mailbox_id: UUID,
        parsed: ParsedEmail,
    ) -> EmailConversation:
        # Prefer linking to an existing parent via In-Reply-To / References
        parent: Email | None = None
        if parsed.in_reply_to:
            parent = self.find_by_internet_message_id(
                mailbox_id=mailbox_id,
                internet_message_id=parsed.in_reply_to,
            )
        if parent is None:
            for ref in reversed(parsed.references):
                parent = self.find_by_internet_message_id(
                    mailbox_id=mailbox_id,
                    internet_message_id=ref,
                )
                if parent is not None:
                    break

        received_at = _as_utc(parsed.received_at)

        if parent is not None and parent.conversation_id is not None:
            conversation = self._session.get(EmailConversation, parent.conversation_id)
            if conversation is not None:
                latest = _as_utc(conversation.latest_email_at)
                if received_at and (latest is None or received_at > latest):
                    conversation.latest_email_at = received_at
                    self._session.add(conversation)
                return conversation

        external_conversation_id = conversation_root_id(parsed)
        statement = select(EmailConversation).where(
            EmailConversation.mailbox_id == mailbox_id,
            EmailConversation.external_conversation_id == external_conversation_id,
        )
        existing = self._session.scalar(statement)
        if existing is not None:
            latest = _as_utc(existing.latest_email_at)
            if received_at and (latest is None or received_at > latest):
                existing.latest_email_at = received_at
                self._session.add(existing)
            return existing

        conversation = EmailConversation(
            mailbox_id=mailbox_id,
            external_conversation_id=external_conversation_id,
            subject_normalized=(parsed.subject or "").strip().lower() or None,
            latest_email_at=parsed.received_at,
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

    def persist_parsed_message(
        self,
        *,
        organization_id: UUID,
        mailbox_id: UUID,
        folder_name: str,
        uid_validity: int,
        external_uid: int,
        parsed: ParsedEmail,
    ) -> tuple[Email, bool]:
        existing = self.get_by_imap_identity(
            mailbox_id=mailbox_id,
            folder_name=folder_name,
            uid_validity=uid_validity,
            external_uid=external_uid,
        )
        if existing is not None:
            return existing, False

        conversation = self.resolve_conversation(mailbox_id=mailbox_id, parsed=parsed)
        external_message_id = build_external_message_id(
            folder_name=folder_name,
            uid_validity=uid_validity,
            external_uid=external_uid,
        )
        email = Email(
            organization_id=organization_id,
            mailbox_id=mailbox_id,
            conversation_id=conversation.id,
            folder_name=folder_name,
            uid_validity=uid_validity,
            external_uid=external_uid,
            external_message_id=external_message_id,
            internet_message_id=parsed.internet_message_id,
            in_reply_to=parsed.in_reply_to,
            references_header=parsed.references_header,
            from_address=parsed.from_address,
            from_name=parsed.from_name,
            to_recipients=parsed.to_recipients,
            cc_recipients=parsed.cc_recipients,
            subject=parsed.subject or "(no subject)",
            received_at=parsed.received_at,
            body_text=parsed.body_text or "",
            body_html=parsed.body_html,
            body_preview=parsed.body_preview,
            has_attachments=parsed.has_attachments,
            attachments_metadata=[
                {
                    "filename": a.filename,
                    "content_type": a.content_type,
                    "size": a.size,
                    "content_id": a.content_id,
                    "is_inline": a.is_inline,
                }
                for a in parsed.attachments
            ],
            ingestion_status=IngestionStatus.RECEIVED,
        )
        try:
            with self._session.begin_nested():
                self._session.add(email)
                self._session.flush()
                self._sync_recipients(email)
            return email, True
        except IntegrityError:
            existing = self.get_by_imap_identity(
                mailbox_id=mailbox_id,
                folder_name=folder_name,
                uid_validity=uid_validity,
                external_uid=external_uid,
            )
            if existing is None:
                raise
            return existing, False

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
