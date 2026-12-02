"""Mailbox sync state persistence."""

from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import SyncMode, SyncStatus
from app.models.mailbox_sync_state import MailboxSyncState


class SyncStateRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(
        self,
        *,
        mailbox_id: UUID,
        folder_name: str,
    ) -> MailboxSyncState | None:
        statement = select(MailboxSyncState).where(
            MailboxSyncState.mailbox_id == mailbox_id,
            MailboxSyncState.folder_name == folder_name,
        )
        return self._session.scalar(statement)

    def get_or_create(
        self,
        *,
        mailbox_id: UUID,
        folder_name: str,
        backfill_start_date: date | None = None,
    ) -> MailboxSyncState:
        existing = self.get(mailbox_id=mailbox_id, folder_name=folder_name)
        if existing is not None:
            return existing
        state = MailboxSyncState(
            mailbox_id=mailbox_id,
            folder_name=folder_name,
            backfill_start_date=backfill_start_date,
            sync_mode=SyncMode.IDLE,
            sync_status=SyncStatus.IDLE,
            backfill_completed=False,
            backfill_imported_count=0,
        )
        self._session.add(state)
        self._session.flush()
        return state

    def save(self, state: MailboxSyncState) -> MailboxSyncState:
        self._session.add(state)
        self._session.flush()
        return state
