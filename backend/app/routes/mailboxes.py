"""Mailbox metadata endpoints (no credentials, no live sync in Phase 1)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_verified_organization
from app.models.organization import Organization
from app.repositories.mailbox import MailboxRepository
from app.schemas.mailbox import MailboxCreate, MailboxRead

router = APIRouter(prefix="/mailboxes", tags=["mailboxes"])


@router.post("", response_model=MailboxRead, status_code=status.HTTP_201_CREATED)
def create_mailbox(
    payload: MailboxCreate,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> MailboxRead:
    mailbox = MailboxRepository(db).create(
        organization_id=organization.id,
        mailbox_address=str(payload.mailbox_address),
        display_name=payload.display_name,
        mailbox_type=payload.mailbox_type,
        is_active=payload.is_active,
    )
    return MailboxRead.model_validate(mailbox)


@router.get("", response_model=list[MailboxRead])
def list_mailboxes(
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> list[MailboxRead]:
    mailboxes = MailboxRepository(db).list_for_organization(organization.id)
    return [MailboxRead.model_validate(m) for m in mailboxes]
