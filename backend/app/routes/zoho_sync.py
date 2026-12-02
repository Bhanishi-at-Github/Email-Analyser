"""Zoho IMAP backfill and sync endpoints."""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_db, get_session_factory
from app.dependencies import get_verified_organization
from app.models.organization import Organization
from app.repositories.mailbox import MailboxRepository
from app.schemas.sync import (
    BackfillRequest,
    SyncRequest,
    SyncRunResponse,
    SyncStatusResponse,
)
from app.services.zoho_sync import ZohoSyncService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/integrations/zoho", tags=["zoho-imap"])


def _sync_service() -> ZohoSyncService:
    """Build sync service with the live session factory (never a stale import)."""
    return ZohoSyncService(get_session_factory(), settings=get_settings())


def _to_status_response(state) -> SyncStatusResponse:  # type: ignore[no-untyped-def]
    return SyncStatusResponse(
        mailbox_id=state.mailbox_id,
        folder_name=state.folder_name,
        uid_validity=state.uid_validity,
        sync_mode=state.sync_mode,
        backfill_start_date=state.backfill_start_date,
        backfill_boundary_uid=state.backfill_boundary_uid,
        last_backfill_uid=state.last_backfill_uid,
        last_processed_uid=state.last_processed_uid,
        backfill_completed=state.backfill_completed,
        backfill_total_candidates=state.backfill_total_candidates,
        historical_emails_imported=int(state.backfill_imported_count or 0),
        last_synced_at=state.last_synced_at,
        sync_status=state.sync_status,
        last_error=state.last_error,
    )


def _require_org_mailbox(
    db: Session,
    *,
    mailbox_id: UUID,
    organization_id: UUID,
) -> None:
    mailbox = MailboxRepository(db).get_by_id(mailbox_id)
    if mailbox is None or mailbox.organization_id != organization_id:
        raise HTTPException(status_code=404, detail="Mailbox not found")


@router.post("/backfill", response_model=SyncRunResponse)
async def start_backfill(
    payload: BackfillRequest,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> SyncRunResponse:
    _require_org_mailbox(
        db,
        mailbox_id=payload.mailbox_id,
        organization_id=organization.id,
    )
    service = _sync_service()

    def _run() -> SyncRunResponse:
        result = service.run_backfill(
            organization_id=organization.id,
            mailbox_id=payload.mailbox_id,
            folder_name=payload.folder_name,
            max_batches=payload.max_batches,
        )
        return SyncRunResponse(
            mailbox_id=result.mailbox_id,
            folder_name=result.folder_name,
            mode=result.mode,
            imported=result.imported,
            skipped=result.skipped,
            processed_uid_count=len(result.processed_uids),
            backfill_completed=result.backfill_completed,
            last_processed_uid=result.last_processed_uid,
            message=result.message,
        )

    try:
        return await asyncio.to_thread(_run)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Backfill failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/backfill/status", response_model=SyncStatusResponse)
def backfill_status(
    mailbox_id: UUID = Query(...),
    folder_name: str | None = Query(default=None),
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> SyncStatusResponse:
    _require_org_mailbox(
        db,
        mailbox_id=mailbox_id,
        organization_id=organization.id,
    )
    service = _sync_service()
    state = service.get_status(db, mailbox_id=mailbox_id, folder_name=folder_name)
    if state is None:
        raise HTTPException(status_code=404, detail="Sync state not found")
    return _to_status_response(state)


@router.post("/sync", response_model=SyncRunResponse)
async def run_sync(
    payload: SyncRequest,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> SyncRunResponse:
    _require_org_mailbox(
        db,
        mailbox_id=payload.mailbox_id,
        organization_id=organization.id,
    )
    service = _sync_service()

    def _run() -> SyncRunResponse:
        result = service.run_incremental_sync(
            organization_id=organization.id,
            mailbox_id=payload.mailbox_id,
            folder_name=payload.folder_name,
            max_batches=payload.max_batches,
        )
        return SyncRunResponse(
            mailbox_id=result.mailbox_id,
            folder_name=result.folder_name,
            mode=result.mode,
            imported=result.imported,
            skipped=result.skipped,
            processed_uid_count=len(result.processed_uids),
            backfill_completed=result.backfill_completed,
            last_processed_uid=result.last_processed_uid,
            message=result.message,
        )

    try:
        return await asyncio.to_thread(_run)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Incremental sync failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/status", response_model=SyncStatusResponse)
def sync_status(
    mailbox_id: UUID = Query(...),
    folder_name: str | None = Query(default=None),
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> SyncStatusResponse:
    return backfill_status(
        mailbox_id=mailbox_id,
        folder_name=folder_name,
        organization=organization,
        db=db,
    )
