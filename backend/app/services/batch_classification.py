"""Production-oriented batch AI classification without Redis/Celery."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.ai.provider import AIProvider, AIProviderError, get_ai_provider
from app.config import Settings, get_settings
from app.models.ai_processing_job import AiBatchRun
from app.models.email import Email
from app.models.email_classification import EmailClassification
from app.models.enums import AiJobStatus, AiJobType
from app.repositories.ai import AiJobRepository
from app.schemas.ai import BatchFailedItem, BatchRunRead, BatchSummaryRead
from app.services.email_intelligence import HUMAN_CORRECTION_MODEL, EmailIntelligenceService

logger = logging.getLogger(__name__)


class BatchClassificationService:
    def __init__(
        self,
        session: Session,
        *,
        provider: AIProvider | None = None,
        settings: Settings | None = None,
        durable_progress: bool = False,
        sleep_fn=time.sleep,  # type: ignore[no-untyped-def]
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._provider = provider or get_ai_provider(self._settings)
        self._jobs = AiJobRepository(session)
        self._durable_progress = durable_progress
        self._sleep = sleep_fn
        self._intelligence = EmailIntelligenceService(
            session,
            provider=self._provider,
            settings=self._settings,
        )

    def start_batch(
        self,
        *,
        organization_id: UUID,
        mailbox_id: UUID | None = None,
        email_ids: list[UUID] | None = None,
        force: bool = False,
        limit: int | None = None,
        only_unclassified: bool = True,
        extract_action_items: bool = True,
        analyze_threads: bool = True,
        force_threads: bool = False,
    ) -> BatchRunRead:
        effective_limit = limit or self._settings.ai_batch_size
        targets = self._resolve_targets(
            organization_id=organization_id,
            mailbox_id=mailbox_id,
            email_ids=email_ids,
            limit=effective_limit,
            only_unclassified=only_unclassified,
            force=force,
        )
        options = {
            "mailbox_id": str(mailbox_id) if mailbox_id else None,
            "force": force,
            "limit": effective_limit,
            "only_unclassified": only_unclassified,
            "extract_action_items": extract_action_items,
            "analyze_threads": analyze_threads,
            "force_threads": force_threads,
        }
        batch = self._jobs.create_batch(
            organization_id=organization_id,
            status=AiJobStatus.PROCESSING,
            force_reprocess=force,
            total_count=len(targets),
            pending_count=len(targets),
            processing_count=0,
            completed_count=0,
            failed_count=0,
            skipped_count=0,
            threads_processed_count=0,
            threads_failed_count=0,
            failure_summary=[],
            request_options=options,
            target_email_ids=[str(eid) for eid in targets],
            completed_email_ids=[],
            skipped_email_ids=[],
            model_provider=self._provider.provider_name,
            model_name=self._provider.model_name,
            prompt_version=self._settings.ai_email_prompt_version,
            started_at=datetime.now(timezone.utc),
        )
        self._checkpoint()
        return self._process_email_ids(
            batch,
            organization_id=organization_id,
            email_ids=targets,
            force=force,
            extract_action_items=extract_action_items,
            analyze_threads=analyze_threads,
            force_threads=force_threads,
        )

    def resume_batch(
        self,
        *,
        organization_id: UUID,
        batch_id: UUID,
        extract_action_items: bool | None = None,
        analyze_threads: bool | None = None,
    ) -> BatchRunRead:
        batch = self._jobs.get_batch(batch_id, organization_id)
        if batch is None:
            raise ValueError("Batch not found")

        options = dict(batch.request_options or {})
        force = bool(options.get("force", batch.force_reprocess))
        extract = (
            extract_action_items
            if extract_action_items is not None
            else bool(options.get("extract_action_items", True))
        )
        do_threads = (
            analyze_threads
            if analyze_threads is not None
            else bool(options.get("analyze_threads", True))
        )
        force_threads = bool(options.get("force_threads", False))

        done = set(batch.completed_email_ids or []) | set(batch.skipped_email_ids or [])
        remaining = [
            UUID(eid)
            for eid in (batch.target_email_ids or [])
            if eid not in done
        ]
        # Include previously failed IDs that are still in targets.
        failed_ids = {
            item.get("email_id")
            for item in (batch.failure_summary or [])
            if item.get("email_id")
        }
        remaining_set = {str(eid) for eid in remaining}
        for fid in failed_ids:
            if fid and fid not in done and fid not in remaining_set:
                remaining.append(UUID(fid))

        if not remaining:
            if batch.status != AiJobStatus.COMPLETED:
                batch.status = AiJobStatus.COMPLETED
                batch.completed_at = datetime.now(timezone.utc)
                batch.pending_count = 0
                batch.processing_count = 0
                self._session.add(batch)
                self._checkpoint()
            return BatchRunRead.model_validate(batch)

        batch.status = AiJobStatus.PROCESSING
        batch.pending_count = len(remaining)
        batch.processing_count = 0
        # Clear failures that will be retried.
        batch.failure_summary = [
            item
            for item in (batch.failure_summary or [])
            if item.get("email_id") not in {str(eid) for eid in remaining}
        ]
        batch.failed_count = len(batch.failure_summary or [])
        self._session.add(batch)
        self._checkpoint()
        return self._process_email_ids(
            batch,
            organization_id=organization_id,
            email_ids=remaining,
            force=force,
            extract_action_items=extract,
            analyze_threads=do_threads,
            force_threads=force_threads,
        )

    def retry_failed(
        self,
        *,
        organization_id: UUID,
        batch_id: UUID,
        extract_action_items: bool = True,
        analyze_threads: bool = True,
    ) -> BatchRunRead:
        batch = self._jobs.get_batch(batch_id, organization_id)
        if batch is None:
            raise ValueError("Batch not found")

        failed_ids = [
            UUID(item["email_id"])
            for item in (batch.failure_summary or [])
            if item.get("email_id")
        ]
        if not failed_ids:
            return BatchRunRead.model_validate(batch)

        options = dict(batch.request_options or {})
        force_threads = bool(options.get("force_threads", False))
        batch.status = AiJobStatus.PROCESSING
        batch.pending_count = len(failed_ids)
        batch.failure_summary = []
        batch.failed_count = 0
        # Keep targets unioned with failed ids for auditability.
        target_set = list(batch.target_email_ids or [])
        for eid in failed_ids:
            sid = str(eid)
            if sid not in target_set:
                target_set.append(sid)
        batch.target_email_ids = target_set
        self._session.add(batch)
        self._checkpoint()
        return self._process_email_ids(
            batch,
            organization_id=organization_id,
            email_ids=failed_ids,
            force=True,
            extract_action_items=extract_action_items,
            analyze_threads=analyze_threads,
            force_threads=force_threads,
        )

    def get_batch(self, *, organization_id: UUID, batch_id: UUID) -> AiBatchRun | None:
        return self._jobs.get_batch(batch_id, organization_id)

    def get_summary(self, *, organization_id: UUID, batch_id: UUID) -> BatchSummaryRead:
        batch = self._jobs.get_batch(batch_id, organization_id)
        if batch is None:
            raise ValueError("Batch not found")
        failed = [
            BatchFailedItem(
                email_id=UUID(item["email_id"]),
                error=str(item.get("error") or ""),
                retryable=bool(item.get("retryable", False)),
            )
            for item in (batch.failure_summary or [])
            if item.get("email_id")
        ]
        done = len(batch.completed_email_ids or []) + len(batch.skipped_email_ids or [])
        total = max(1, int(batch.total_count or 0))
        remaining = max(0, int(batch.total_count or 0) - done - int(batch.failed_count or 0))
        # If failed still counted in total progress denominator, include them as not done.
        remaining = max(
            0,
            len(batch.target_email_ids or [])
            - len(set(batch.completed_email_ids or []) | set(batch.skipped_email_ids or [])),
        )
        progress = min(100.0, round(100.0 * done / total, 2))
        return BatchSummaryRead(
            batch=BatchRunRead.model_validate(batch),
            failed_emails=failed,
            remaining_count=remaining,
            progress_percent=progress,
        )

    def _process_email_ids(
        self,
        batch: AiBatchRun,
        *,
        organization_id: UUID,
        email_ids: list[UUID],
        force: bool,
        extract_action_items: bool,
        analyze_threads: bool,
        force_threads: bool,
    ) -> BatchRunRead:
        conversation_ids: set[UUID] = set()
        delay = max(0.0, float(self._settings.ai_batch_delay_seconds))

        for index, email_id in enumerate(email_ids):
            batch.pending_count = max(0, int(batch.pending_count) - 1)
            batch.processing_count = int(batch.processing_count) + 1
            self._session.add(batch)
            self._checkpoint()

            try:
                if self._jobs.find_processing_for_email(
                    email_id,
                    AiJobType.EMAIL_CLASSIFY,
                ):
                    raise RuntimeError("Email classification already in progress")

                result = self._intelligence.classify_email(
                    organization_id=organization_id,
                    email_id=email_id,
                    force=force,
                    extract_action_items=extract_action_items,
                    batch_id=batch.id,
                )
                batch.processing_count = max(0, int(batch.processing_count) - 1)
                sid = str(email_id)
                if result.skipped:
                    batch.skipped_count = int(batch.skipped_count) + 1
                    skipped = list(batch.skipped_email_ids or [])
                    if sid not in skipped:
                        skipped.append(sid)
                    batch.skipped_email_ids = skipped
                else:
                    batch.completed_count = int(batch.completed_count) + 1
                    completed = list(batch.completed_email_ids or [])
                    if sid not in completed:
                        completed.append(sid)
                    batch.completed_email_ids = completed

                email = self._session.get(Email, email_id)
                if email is not None and email.conversation_id is not None:
                    conversation_ids.add(email.conversation_id)
            except Exception as exc:  # noqa: BLE001 - continue batch on item failure
                retryable = isinstance(exc, AIProviderError) and bool(
                    getattr(exc, "retryable", False)
                )
                logger.warning(
                    "Batch item failed email_id=%s error=%s",
                    email_id,
                    type(exc).__name__,
                )
                batch.processing_count = max(0, int(batch.processing_count) - 1)
                batch.failed_count = int(batch.failed_count) + 1
                summary = list(batch.failure_summary or [])
                summary.append(
                    {
                        "email_id": str(email_id),
                        "error": str(exc)[:500],
                        "retryable": retryable,
                    }
                )
                batch.failure_summary = summary[-100:]

            self._session.add(batch)
            self._checkpoint()

            if delay > 0 and index < len(email_ids) - 1:
                self._sleep(delay)

        if analyze_threads and conversation_ids:
            self._analyze_threads(
                batch,
                organization_id=organization_id,
                conversation_ids=sorted(conversation_ids, key=str),
                force_threads=force_threads or force,
                extract_action_items=extract_action_items,
            )

        if (
            int(batch.completed_count) == 0
            and int(batch.skipped_count) == 0
            and int(batch.failed_count) > 0
        ):
            batch.status = AiJobStatus.FAILED
        else:
            batch.status = AiJobStatus.COMPLETED
        batch.completed_at = datetime.now(timezone.utc)
        batch.pending_count = 0
        batch.processing_count = 0
        self._session.add(batch)
        self._checkpoint()
        self._session.refresh(batch)
        return BatchRunRead.model_validate(batch)

    def _analyze_threads(
        self,
        batch: AiBatchRun,
        *,
        organization_id: UUID,
        conversation_ids: list[UUID],
        force_threads: bool,
        extract_action_items: bool,
    ) -> None:
        # Bound each thread call so one hung provider request cannot stall the batch.
        thread_timeout = max(30.0, float(self._settings.ai_timeout_seconds) * 3)
        for conversation_id in conversation_ids:
            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(
                        self._intelligence.analyze_thread,
                        organization_id=organization_id,
                        conversation_id=conversation_id,
                        force=force_threads,
                        extract_action_items=extract_action_items,
                    )
                    future.result(timeout=thread_timeout)
                batch.threads_processed_count = int(batch.threads_processed_count or 0) + 1
            except FuturesTimeoutError:
                logger.warning(
                    "Batch thread analysis timed out conversation_id=%s timeout=%.1fs",
                    conversation_id,
                    thread_timeout,
                )
                batch.threads_failed_count = int(batch.threads_failed_count or 0) + 1
                summary = list(batch.failure_summary or [])
                summary.append(
                    {
                        "conversation_id": str(conversation_id),
                        "error": f"Thread analysis timed out after {thread_timeout:.0f}s",
                        "retryable": True,
                    }
                )
                batch.failure_summary = summary[-100:]
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Batch thread analysis failed conversation_id=%s error=%s",
                    conversation_id,
                    type(exc).__name__,
                )
                batch.threads_failed_count = int(batch.threads_failed_count or 0) + 1
                summary = list(batch.failure_summary or [])
                summary.append(
                    {
                        "conversation_id": str(conversation_id),
                        "error": str(exc)[:500],
                        "retryable": isinstance(exc, AIProviderError)
                        and bool(getattr(exc, "retryable", False)),
                    }
                )
                batch.failure_summary = summary[-100:]
            self._session.add(batch)
            self._checkpoint()

    def _checkpoint(self) -> None:
        self._session.flush()
        if self._durable_progress:
            self._session.commit()

    def _resolve_targets(
        self,
        *,
        organization_id: UUID,
        mailbox_id: UUID | None,
        email_ids: list[UUID] | None,
        limit: int,
        only_unclassified: bool,
        force: bool,
    ) -> list[UUID]:
        statement = select(Email.id).where(Email.organization_id == organization_id)
        if mailbox_id is not None:
            statement = statement.where(Email.mailbox_id == mailbox_id)
        if email_ids:
            statement = statement.where(Email.id.in_(email_ids))

        if only_unclassified and not force:
            has_current = exists().where(
                EmailClassification.email_id == Email.id,
                EmailClassification.is_current.is_(True),
            )
            statement = statement.where(~has_current)
        elif force:
            # Never target emails whose current classification is a human correction.
            has_human = exists().where(
                EmailClassification.email_id == Email.id,
                EmailClassification.is_current.is_(True),
                EmailClassification.model_name == HUMAN_CORRECTION_MODEL,
            )
            statement = statement.where(~has_human)

        statement = statement.order_by(Email.received_at.asc()).limit(limit)
        return list(self._session.scalars(statement).all())
