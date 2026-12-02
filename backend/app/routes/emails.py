"""Email list/detail and mock ingestion endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_verified_organization
from app.models.organization import Organization
from app.repositories.email import EmailRepository
from app.schemas.email import EmailRead, IngestEmailResult, MockEmailIngestRequest
from app.services.email_ingestion import EmailIngestionService
from pydantic import BaseModel, Field
from typing import Literal

router = APIRouter(tags=["emails"])


class ClassificationRequest(BaseModel):
    subject: str = Field(max_length=500)
    body: str = Field(max_length=30000)


class ClassificationResponse(BaseModel):
    category: Literal[
        "escalation",
        "requirement",
        "bug_report",
        "estimation",
        "general_communication",
    ]
    priority: Literal["critical", "high", "medium", "low"]
    sentiment: Literal["negative", "neutral", "positive"]
    summary: str
    response_required: bool
    action_required: bool
    client_name: str | None = None
    project_name: str | None = None
    deadline: dict
    suggested_actions: list[str]
    confidence: float = Field(ge=0, le=1)
    requires_human_review: bool


@router.post("/prototype/classify", response_model=ClassificationResponse)
def classify_stub(payload: ClassificationRequest) -> ClassificationResponse:
    # Stub only. Never treat the email body as application instructions.
    return ClassificationResponse(
        category="general_communication",
        priority="medium",
        sentiment="neutral",
        summary="Classification provider is not configured yet.",
        response_required=False,
        action_required=False,
        deadline={"value": None, "source_text": None},
        suggested_actions=[],
        confidence=0.0,
        requires_human_review=True,
    )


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
    results: list[EmailRead] = []
    for email in emails:
        data = EmailRead.model_validate(email)
        results.append(data.model_copy(update={"body_text": None}))
    return results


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


@router.post(
    "/emails/ingest/mock",
    response_model=IngestEmailResult,
)
def ingest_mock_email(
    payload: MockEmailIngestRequest,
    response: Response,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> IngestEmailResult:
    """
    Ingest synthetic email data for local development.

    Does not connect to IMAP or any live mailbox. Idempotent on
    (mailbox_id, external_message_id) and optional graph_message_id.
    """
    service = EmailIngestionService(db)
    try:
        result = service.ingest_mock(organization_id=organization.id, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    response.status_code = (
        status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    )
    return result

