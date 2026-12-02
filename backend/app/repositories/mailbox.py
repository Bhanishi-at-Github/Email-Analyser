"""Mailbox persistence helpers."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import MailboxType
from app.models.mailbox import Mailbox


class MailboxRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, mailbox_id: UUID) -> Mailbox | None:
        return self._session.get(Mailbox, mailbox_id)

    def get_by_address(
        self,
        *,
        organization_id: UUID,
        mailbox_address: str,
    ) -> Mailbox | None:
        statement = select(Mailbox).where(
            Mailbox.organization_id == organization_id,
            Mailbox.mailbox_address == mailbox_address,
        )
        return self._session.scalar(statement)

    def create(
        self,
        *,
        organization_id: UUID,
        mailbox_address: str,
        display_name: str,
        mailbox_type: MailboxType = MailboxType.SHARED,
        is_active: bool = True,
    ) -> Mailbox:
        mailbox = Mailbox(
            organization_id=organization_id,
            mailbox_address=mailbox_address,
            display_name=display_name,
            mailbox_type=mailbox_type,
            is_active=is_active,
        )
        self._session.add(mailbox)
        self._session.flush()
        return mailbox

    def list_for_organization(self, organization_id: UUID) -> list[Mailbox]:
        statement = select(Mailbox).where(Mailbox.organization_id == organization_id)
        return list(self._session.scalars(statement).all())
