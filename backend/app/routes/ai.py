"""AI classification, thread intelligence, action items, and batch APIs."""

from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.ai.provider import AIProviderError, get_ai_provider
from app.config import get_settings
from app.db.session import get_db
from app.dependencies import get_verified_organization
from app.models.enums import ActionItemStatus, EmailCategory, Priority
from app.models.organization import Organization
from app.repositories.ai import ActionItemRepository, ClassificationQueryRepository
from app.repositories.classification import ClassificationRepository
from app.schemas.ai import (
    ActionItemRead,
    ActionItemUpdate,
    BatchClassifyRequest,
    BatchRetryRequest,
    BatchRunRead,
    BatchSummaryRead,
    ClassifyEmailRequest,
    ClassifyEmailResponse,
    ClassifyThreadRequest,
    ClassifyThreadResponse,
    ReprocessRequest,
    ThreadIntelligenceRead,
)
from app.schemas.classification import (
    ClassificationCorrectionRequest,
    ClassificationRead,
)
from app.services.batch_classification import BatchClassificationService
from app.services.classification import ClassificationService
from app.services.email_intelligence import EmailIntelligenceService
from app.repositories.user import UserRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["ai-intelligence"])


def _intelligence(db: Session) -> EmailIntelligenceService:
    return EmailIntelligenceService(db, provider=get_ai_provider(get_settings()))


def _batch_service(db: Session) -> BatchClassificationService:
    return BatchClassificationService(
        db,
        provider=get_ai_provider(get_settings()),
        durable_progress=True,
    )


@router.post("/classify/batch", response_model=BatchRunRead)
def classify_batch(
    payload: BatchClassifyRequest,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> BatchRunRead:
    """Start a batch. Defaults to unclassified-only and settings.ai_batch_size."""
    return _batch_service(db).start_batch(
        organization_id=organization.id,
        mailbox_id=payload.mailbox_id,
        email_ids=payload.email_ids,
        force=payload.force,
        limit=payload.limit,
        only_unclassified=payload.only_unclassified,
        extract_action_items=payload.extract_action_items,
        analyze_threads=payload.analyze_threads,
        force_threads=payload.force_threads,
    )


@router.get("/classify/batch/{batch_id}", response_model=BatchRunRead)
def get_batch_status(
    batch_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> BatchRunRead:
    batch = _batch_service(db).get_batch(
        organization_id=organization.id,
        batch_id=batch_id,
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    return BatchRunRead.model_validate(batch)


@router.get("/classify/batch/{batch_id}/summary", response_model=BatchSummaryRead)
def get_batch_summary(
    batch_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> BatchSummaryRead:
    try:
        return _batch_service(db).get_summary(
            organization_id=organization.id,
            batch_id=batch_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/classify/batch/{batch_id}/resume", response_model=BatchRunRead)
def resume_batch(
    batch_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> BatchRunRead:
    try:
        return _batch_service(db).resume_batch(
            organization_id=organization.id,
            batch_id=batch_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/classify/batch/{batch_id}/retry-failed", response_model=BatchRunRead)
def retry_failed_batch(
    batch_id: UUID,
    payload: BatchRetryRequest | None = None,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> BatchRunRead:
    body = payload or BatchRetryRequest()
    try:
        return _batch_service(db).retry_failed(
            organization_id=organization.id,
            batch_id=batch_id,
            extract_action_items=body.extract_action_items,
            analyze_threads=body.analyze_threads,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/classify/thread/{thread_id}", response_model=ClassifyThreadResponse)
def classify_thread(
    thread_id: UUID,
    payload: ClassifyThreadRequest | None = None,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ClassifyThreadResponse:
    body = payload or ClassifyThreadRequest()
    service = _intelligence(db)
    try:
        return service.analyze_thread(
            organization_id=organization.id,
            conversation_id=thread_id,
            force=body.force,
            extract_action_items=body.extract_action_items,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("classify_thread failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/classify/{email_id}", response_model=ClassifyEmailResponse)
def classify_email(
    email_id: UUID,
    payload: ClassifyEmailRequest | None = None,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ClassifyEmailResponse:
    body = payload or ClassifyEmailRequest()
    service = _intelligence(db)
    try:
        return service.classify_email(
            organization_id=organization.id,
            email_id=email_id,
            force=body.force,
            extract_action_items=body.extract_action_items,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("classify_email failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/classifications", response_model=list[ClassificationRead])
def list_classifications(
    organization: Organization = Depends(get_verified_organization),
    category: EmailCategory | None = Query(default=None),
    priority: Priority | None = Query(default=None),
    requires_human_review: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ClassificationRead]:
    rows = ClassificationQueryRepository(db).list_current(
        organization.id,
        category=category.value if category else None,
        priority=priority.value if priority else None,
        requires_human_review=requires_human_review,
        limit=limit,
        offset=offset,
    )
    return [ClassificationRead.model_validate(row) for row in rows]


@router.get("/classifications/{email_id}", response_model=ClassificationRead)
def get_classification(
    email_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ClassificationRead:
    from app.repositories.email import EmailRepository

    email = EmailRepository(db).get_by_id(email_id, organization_id=organization.id)
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")
    current = ClassificationRepository(db).get_current_for_email(email_id)
    if current is None:
        raise HTTPException(status_code=404, detail="Classification not found")
    return ClassificationRead.model_validate(current)


@router.patch("/classifications/{email_id}", response_model=ClassificationRead)
def correct_classification(
    email_id: UUID,
    payload: ClassificationCorrectionRequest,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ClassificationRead:
    """Apply allowlisted human corrections; preserves original AI rows."""
    updates: dict = {}
    if payload.category is not None:
        updates["category"] = payload.category
    if payload.priority is not None:
        updates["priority"] = payload.priority
    if payload.summary is not None:
        updates["summary"] = payload.summary
    if not updates:
        raise HTTPException(status_code=400, detail="No correction fields provided")

    users = UserRepository(db)
    actor = None
    if payload.actor_user_id is not None:
        actor = users.get_by_id(payload.actor_user_id, organization_id=organization.id)
        if actor is None:
            raise HTTPException(status_code=404, detail="Actor user not found")
    else:
        org_users = users.list_for_organization(organization.id, limit=1, offset=0)
        actor = org_users[0] if org_users else None
        if actor is None:
            raise HTTPException(
                status_code=400,
                detail="No organization user available to attribute the correction",
            )

    try:
        return ClassificationService(db).apply_corrections(
            email_id=email_id,
            actor_user_id=actor.id,
            updates=updates,
            organization_id=organization.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/threads/{thread_id}", response_model=ThreadIntelligenceRead)
def get_thread_intelligence(
    thread_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ThreadIntelligenceRead:
    """Fetch existing thread intelligence. Does not run classification.

    To generate intelligence, use POST /api/ai/classify/thread/{thread_id}.
    """
    from app.repositories.ai import ThreadIntelligenceRepository
    from app.models.email import Email
    from sqlalchemy import select

    has_email = db.scalar(
        select(Email.id).where(
            Email.conversation_id == thread_id,
            Email.organization_id == organization.id,
        )
    )
    if has_email is None:
        raise HTTPException(status_code=404, detail="Thread not found")
    current = ThreadIntelligenceRepository(db).get_current(thread_id)
    if current is None:
        # Conversation exists; intelligence has not been generated yet.
        # 404 is reserved for missing/inaccessible conversations.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Thread intelligence has not been generated yet. "
                f"POST /api/ai/classify/thread/{thread_id} to create it."
            ),
        )
    return ThreadIntelligenceRead.model_validate(current)


@router.get("/action-items", response_model=list[ActionItemRead])
def list_action_items(
    organization: Organization = Depends(get_verified_organization),
    status_filter: ActionItemStatus | None = Query(default=None, alias="status"),
    email_id: UUID | None = Query(default=None),
    conversation_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ActionItemRead]:
    rows = ActionItemRepository(db).list_for_org(
        organization.id,
        status=status_filter,
        email_id=email_id,
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )
    return [ActionItemRead.model_validate(row) for row in rows]


@router.patch("/action-items/{action_item_id}", response_model=ActionItemRead)
def update_action_item(
    action_item_id: UUID,
    payload: ActionItemUpdate,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ActionItemRead:
    repo = ActionItemRepository(db)
    item = repo.get(action_item_id, organization.id)
    if item is None:
        raise HTTPException(status_code=404, detail="Action item not found")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(item, key, value)
    db.add(item)
    db.commit()
    db.refresh(item)
    return ActionItemRead.model_validate(item)


@router.post("/reprocess/{email_id}", response_model=ClassifyEmailResponse)
def reprocess_email(
    email_id: UUID,
    payload: ReprocessRequest | None = None,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ClassifyEmailResponse:
    body = payload or ReprocessRequest()
    service = _intelligence(db)
    try:
        return service.classify_email(
            organization_id=organization.id,
            email_id=email_id,
            force=True,
            extract_action_items=body.extract_action_items,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("reprocess_email failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
