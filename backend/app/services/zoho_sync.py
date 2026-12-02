"""Zoho IMAP historical backfill and incremental synchronization."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.integrations.zoho.email_parser import parse_email_message
from app.integrations.zoho.imap_client import ImapClientProtocol, ZohoImapClient
from app.models.enums import SyncMode, SyncStatus
from app.models.mailbox import Mailbox
from app.models.mailbox_sync_state import MailboxSyncState
from app.repositories.mailbox import MailboxRepository
from app.repositories.sync_state import SyncStateRepository
from app.services.imap_ingestion import ImapIngestionService

logger = logging.getLogger(__name__)

_JOB_LOCKS: dict[str, threading.Lock] = {}
_JOB_LOCKS_GUARD = threading.Lock()


def _job_lock(key: str) -> threading.Lock:
    with _JOB_LOCKS_GUARD:
        if key not in _JOB_LOCKS:
            _JOB_LOCKS[key] = threading.Lock()
        return _JOB_LOCKS[key]


@dataclass
class SyncRunResult:
    mailbox_id: UUID
    folder_name: str
    mode: str
    imported: int
    skipped: int
    processed_uids: list[int]
    backfill_completed: bool
    last_processed_uid: int | None
    message: str


class ZohoSyncService:
    """Orchestrates resumable backfill and incremental IMAP sync."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        settings: Settings | None = None,
        imap_client_factory: Callable[[], ImapClientProtocol] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings or get_settings()
        self._imap_client_factory = imap_client_factory or (
            lambda: ZohoImapClient(self._settings)
        )

    def run_backfill(
        self,
        *,
        organization_id: UUID,
        mailbox_id: UUID,
        folder_name: str | None = None,
        max_batches: int | None = None,
    ) -> SyncRunResult:
        folder = folder_name or self._settings.imap_folder or "INBOX"
        lock = _job_lock(f"{mailbox_id}:{folder}:backfill")
        if not lock.acquire(blocking=False):
            raise RuntimeError("Backfill already running for this mailbox/folder")
        try:
            return self._run_backfill(
                organization_id=organization_id,
                mailbox_id=mailbox_id,
                folder_name=folder,
                max_batches=max_batches,
            )
        finally:
            lock.release()

    def run_incremental_sync(
        self,
        *,
        organization_id: UUID,
        mailbox_id: UUID,
        folder_name: str | None = None,
        max_batches: int | None = None,
    ) -> SyncRunResult:
        folder = folder_name or self._settings.imap_folder or "INBOX"
        lock = _job_lock(f"{mailbox_id}:{folder}:sync")
        if not lock.acquire(blocking=False):
            raise RuntimeError("Incremental sync already running for this mailbox/folder")
        try:
            return self._run_incremental(
                organization_id=organization_id,
                mailbox_id=mailbox_id,
                folder_name=folder,
                max_batches=max_batches,
            )
        finally:
            lock.release()

    def get_status(
        self,
        session: Session,
        *,
        mailbox_id: UUID,
        folder_name: str | None = None,
    ) -> MailboxSyncState | None:
        folder = folder_name or self._settings.imap_folder or "INBOX"
        return SyncStateRepository(session).get(
            mailbox_id=mailbox_id,
            folder_name=folder,
        )

    def _run_backfill(
        self,
        *,
        organization_id: UUID,
        mailbox_id: UUID,
        folder_name: str,
        max_batches: int | None,
    ) -> SyncRunResult:
        imported = 0
        skipped = 0
        processed: list[int] = []
        batch_size = self._settings.imap_backfill_batch_size
        start_date = self._settings.imap_backfill_start_date

        with self._session_factory() as session:
            mailbox = self._require_mailbox(session, mailbox_id, organization_id)
            state_repo = SyncStateRepository(session)
            state = state_repo.get_or_create(
                mailbox_id=mailbox.id,
                folder_name=folder_name,
                backfill_start_date=start_date,
            )
            if state.sync_status == SyncStatus.RUNNING:
                raise RuntimeError("Sync state already marked running")
            if state.backfill_completed:
                session.commit()
                return SyncRunResult(
                    mailbox_id=mailbox_id,
                    folder_name=folder_name,
                    mode="backfill",
                    imported=0,
                    skipped=0,
                    processed_uids=[],
                    backfill_completed=True,
                    last_processed_uid=state.last_processed_uid,
                    message="Backfill already completed",
                )

            state.sync_status = SyncStatus.RUNNING
            state.sync_mode = SyncMode.BACKFILL
            state.last_error = None
            if state.backfill_start_date is None:
                state.backfill_start_date = start_date
            state_repo.save(state)
            session.commit()

        client = self._imap_client_factory()
        try:
            client.connect()
            folder_status = client.select_readonly(folder_name)

            with self._session_factory() as session:
                state = self._load_state(session, mailbox_id, folder_name)
                self._ensure_uid_validity(state, folder_status.uid_validity, session)

                if state.backfill_boundary_uid is None:
                    # Import UIDs strictly below the captured UIDNEXT boundary.
                    state.backfill_boundary_uid = folder_status.uid_next
                    SyncStateRepository(session).save(state)
                    session.commit()
                    logger.info(
                        "Captured backfill boundary uidnext=%s mailbox=%s",
                        folder_status.uid_next,
                        mailbox_id,
                    )

                boundary = int(state.backfill_boundary_uid)
                since = state.backfill_start_date or start_date
                candidate_uids = [
                    uid
                    for uid in client.uid_search_since(since)
                    if uid < boundary
                ]
                candidate_uids.sort()

                resume_after = state.last_backfill_uid or 0
                remaining = [uid for uid in candidate_uids if uid > resume_after]
                state.backfill_total_candidates = len(candidate_uids)
                SyncStateRepository(session).save(state)
                session.commit()

                logger.info(
                    "Backfill candidates=%s remaining=%s resume_after=%s boundary=%s",
                    len(candidate_uids),
                    len(remaining),
                    resume_after,
                    boundary,
                )

            batches_run = 0
            offset = 0
            while offset < len(remaining):
                if max_batches is not None and batches_run >= max_batches:
                    break
                batch = remaining[offset : offset + batch_size]
                offset += batch_size
                batches_run += 1

                raw_messages = client.uid_fetch_peek(batch)
                with self._session_factory() as session:
                    state = self._load_state(session, mailbox_id, folder_name)
                    ingestion = ImapIngestionService(session)
                    for raw in raw_messages:
                        try:
                            parsed = parse_email_message(raw.message)
                            _, created = ingestion.persist_parsed_message(
                                organization_id=organization_id,
                                mailbox_id=mailbox_id,
                                folder_name=folder_name,
                                uid_validity=folder_status.uid_validity,
                                external_uid=raw.uid,
                                parsed=parsed,
                            )
                            if created:
                                imported += 1
                                state.backfill_imported_count = int(
                                    state.backfill_imported_count or 0
                                ) + 1
                            else:
                                skipped += 1
                            # Advance checkpoint only after successful persist.
                            state.last_backfill_uid = raw.uid
                            state.last_processed_uid = raw.uid
                            processed.append(raw.uid)
                            SyncStateRepository(session).save(state)
                            session.commit()
                            logger.info(
                                "Backfill progress uid=%s created=%s imported_total=%s",
                                raw.uid,
                                created,
                                state.backfill_imported_count,
                            )
                        except Exception as exc:
                            session.rollback()
                            state = self._load_state(session, mailbox_id, folder_name)
                            state.sync_status = SyncStatus.FAILED
                            state.last_error = f"Backfill failed at UID {raw.uid}: {exc}"
                            SyncStateRepository(session).save(state)
                            session.commit()
                            logger.exception(
                                "Backfill failed mailbox=%s uid=%s",
                                mailbox_id,
                                raw.uid,
                            )
                            raise

            with self._session_factory() as session:
                state = self._load_state(session, mailbox_id, folder_name)
                completed = False
                if state.last_backfill_uid is not None:
                    remaining_after = [
                        uid
                        for uid in remaining
                        if uid > int(state.last_backfill_uid)
                    ]
                    # If we processed the full remaining set in this run
                    completed = len(remaining_after) == 0 and (
                        max_batches is None or offset >= len(remaining)
                    )
                elif not remaining:
                    completed = True

                if completed:
                    state.backfill_completed = True
                    state.sync_mode = SyncMode.INCREMENTAL
                    state.sync_status = SyncStatus.COMPLETED
                    # Incremental starts at the captured UIDNEXT boundary.
                    if state.last_processed_uid is None:
                        state.last_processed_uid = int(state.backfill_boundary_uid) - 1
                    message = "Backfill completed"
                else:
                    state.sync_status = SyncStatus.IDLE
                    state.sync_mode = SyncMode.BACKFILL
                    message = "Backfill paused/resumable"
                state.last_synced_at = datetime.now(timezone.utc)
                state.last_error = None
                SyncStateRepository(session).save(state)
                mailbox = session.get(Mailbox, mailbox_id)
                if mailbox is not None:
                    mailbox.last_sync_at = state.last_synced_at
                    session.add(mailbox)
                session.commit()
                return SyncRunResult(
                    mailbox_id=mailbox_id,
                    folder_name=folder_name,
                    mode="backfill",
                    imported=imported,
                    skipped=skipped,
                    processed_uids=processed,
                    backfill_completed=bool(state.backfill_completed),
                    last_processed_uid=state.last_processed_uid,
                    message=message,
                )
        except Exception as exc:
            with self._session_factory() as session:
                state = SyncStateRepository(session).get(
                    mailbox_id=mailbox_id,
                    folder_name=folder_name,
                )
                if state is not None:
                    state.sync_status = SyncStatus.FAILED
                    state.last_error = str(exc)
                    SyncStateRepository(session).save(state)
                    session.commit()
            raise
        finally:
            client.close()

    def _run_incremental(
        self,
        *,
        organization_id: UUID,
        mailbox_id: UUID,
        folder_name: str,
        max_batches: int | None,
    ) -> SyncRunResult:
        imported = 0
        skipped = 0
        processed: list[int] = []
        batch_size = self._settings.imap_sync_batch_size

        with self._session_factory() as session:
            self._require_mailbox(session, mailbox_id, organization_id)
            state = SyncStateRepository(session).get_or_create(
                mailbox_id=mailbox_id,
                folder_name=folder_name,
                backfill_start_date=self._settings.imap_backfill_start_date,
            )
            if not state.backfill_completed or state.backfill_boundary_uid is None:
                raise RuntimeError(
                    "Backfill must complete before incremental sync can start"
                )
            if state.sync_status == SyncStatus.RUNNING:
                raise RuntimeError("Sync already running")
            state.sync_status = SyncStatus.RUNNING
            state.sync_mode = SyncMode.INCREMENTAL
            state.last_error = None
            SyncStateRepository(session).save(state)
            session.commit()
            boundary = int(state.backfill_boundary_uid)
            last_processed = int(state.last_processed_uid or (boundary - 1))

        client = self._imap_client_factory()
        try:
            client.connect()
            folder_status = client.select_readonly(folder_name)

            with self._session_factory() as session:
                state = self._load_state(session, mailbox_id, folder_name)
                self._ensure_uid_validity(state, folder_status.uid_validity, session)
                session.commit()

            # New mail receives UIDs >= original UIDNEXT boundary.
            # Also include anything > last_processed to catch gap fills.
            min_uid = max(boundary, last_processed + 1)
            new_uids = client.uid_search_uid_range(min_uid)
            new_uids = [uid for uid in sorted(new_uids) if uid >= min_uid]
            logger.info(
                "Incremental candidates=%s min_uid=%s mailbox=%s",
                len(new_uids),
                min_uid,
                mailbox_id,
            )

            batches_run = 0
            offset = 0
            while offset < len(new_uids):
                if max_batches is not None and batches_run >= max_batches:
                    break
                batch = new_uids[offset : offset + batch_size]
                offset += batch_size
                batches_run += 1
                raw_messages = client.uid_fetch_peek(batch)
                with self._session_factory() as session:
                    state = self._load_state(session, mailbox_id, folder_name)
                    ingestion = ImapIngestionService(session)
                    for raw in raw_messages:
                        parsed = parse_email_message(raw.message)
                        _, created = ingestion.persist_parsed_message(
                            organization_id=organization_id,
                            mailbox_id=mailbox_id,
                            folder_name=folder_name,
                            uid_validity=folder_status.uid_validity,
                            external_uid=raw.uid,
                            parsed=parsed,
                        )
                        if created:
                            imported += 1
                        else:
                            skipped += 1
                        state.last_processed_uid = raw.uid
                        processed.append(raw.uid)
                        SyncStateRepository(session).save(state)
                        session.commit()

            with self._session_factory() as session:
                state = self._load_state(session, mailbox_id, folder_name)
                state.sync_status = SyncStatus.COMPLETED
                state.sync_mode = SyncMode.INCREMENTAL
                state.last_synced_at = datetime.now(timezone.utc)
                state.last_error = None
                SyncStateRepository(session).save(state)
                mailbox = session.get(Mailbox, mailbox_id)
                if mailbox is not None:
                    mailbox.last_sync_at = state.last_synced_at
                    session.add(mailbox)
                session.commit()
                return SyncRunResult(
                    mailbox_id=mailbox_id,
                    folder_name=folder_name,
                    mode="incremental",
                    imported=imported,
                    skipped=skipped,
                    processed_uids=processed,
                    backfill_completed=True,
                    last_processed_uid=state.last_processed_uid,
                    message="Incremental sync completed",
                )
        except Exception as exc:
            with self._session_factory() as session:
                state = SyncStateRepository(session).get(
                    mailbox_id=mailbox_id,
                    folder_name=folder_name,
                )
                if state is not None and state.sync_status != SyncStatus.NEEDS_RESET:
                    state.sync_status = SyncStatus.FAILED
                    state.last_error = str(exc)
                    SyncStateRepository(session).save(state)
                    session.commit()
            raise
        finally:
            client.close()

    def _require_mailbox(
        self,
        session: Session,
        mailbox_id: UUID,
        organization_id: UUID,
    ) -> Mailbox:
        mailbox = MailboxRepository(session).get_by_id(mailbox_id)
        if mailbox is None or mailbox.organization_id != organization_id:
            raise ValueError("Mailbox not found for organization")
        return mailbox

    def _load_state(
        self,
        session: Session,
        mailbox_id: UUID,
        folder_name: str,
    ) -> MailboxSyncState:
        state = SyncStateRepository(session).get(
            mailbox_id=mailbox_id,
            folder_name=folder_name,
        )
        if state is None:
            raise RuntimeError("Sync state missing")
        return state

    def _ensure_uid_validity(
        self,
        state: MailboxSyncState,
        current_uid_validity: int,
        session: Session,
    ) -> None:
        if state.uid_validity is None:
            state.uid_validity = current_uid_validity
            SyncStateRepository(session).save(state)
            return
        if int(state.uid_validity) != int(current_uid_validity):
            logger.error(
                "UIDVALIDITY changed old=%s new=%s mailbox=%s folder=%s",
                state.uid_validity,
                current_uid_validity,
                state.mailbox_id,
                state.folder_name,
            )
            state.sync_status = SyncStatus.NEEDS_RESET
            state.last_error = (
                f"UIDVALIDITY changed from {state.uid_validity} to "
                f"{current_uid_validity}; refusing to continue with stale UIDs"
            )
            SyncStateRepository(session).save(state)
            session.commit()
            raise RuntimeError(state.last_error)
