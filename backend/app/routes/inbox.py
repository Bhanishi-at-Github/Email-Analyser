"""Public inbox/thread read APIs under /api."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_verified_organization
from app.models.email import Email
from app.models.email_conversation import EmailConversation
from app.models.organization import Organization
from app.repositories.email import EmailRepository
from app.schemas.email import EmailRead
from app.schemas.sync import ThreadRead

router = APIRouter(tags=["inbox"])


@router.get("/emails", response_model=list[EmailRead])
def list_emails(
    organization: Organization = Depends(get_verified_organization),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[EmailRead]:
    emails = EmailRepository(db).list_for_organization(
        organization.id,
        limit=limit,
        offset=offset,
    )
    return [
        EmailRead.model_validate(email).model_copy(
            update={"body_text": None, "body_html": None}
        )
        for email in emails
    ]


@router.get("/emails/{email_id}", response_model=EmailRead)
def get_email(
    email_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> EmailRead:
    email = EmailRepository(db).get_by_id(email_id, organization_id=organization.id)
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")
    return EmailRead.model_validate(email)


@router.get("/threads/{thread_id}", response_model=ThreadRead)
def get_thread(
    thread_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ThreadRead:
    conversation = db.get(EmailConversation, thread_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Thread not found")

    # Ensure the conversation belongs to an org mailbox via related emails
    email_ids = list(
        db.scalars(
            select(Email.id)
            .where(
                Email.conversation_id == conversation.id,
                Email.organization_id == organization.id,
            )
            .order_by(Email.received_at.asc())
        ).all()
    )
    if not email_ids:
        raise HTTPException(status_code=404, detail="Thread not found")

    return ThreadRead(
        id=conversation.id,
        mailbox_id=conversation.mailbox_id,
        external_conversation_id=conversation.external_conversation_id,
        subject_normalized=conversation.subject_normalized,
        latest_email_at=conversation.latest_email_at,
        email_ids=email_ids,
    )
