# Implementation Plan

## Milestone 0 - Local foundation
- [ ] Create backend package and configuration.
- [ ] Install and run local PostgreSQL and Redis (native services; no containers).
- [ ] Add `/health`.
- [ ] Add linting, formatting, and pytest.
- [ ] Add CI workflow.

## Milestone 1 - Persistence
- [ ] SQLAlchemy models.
- [ ] Alembic migration.
- [ ] Email repository.
- [ ] Unique mailbox/message key.
- [ ] Classification history and correction audit.
- [ ] Tests for deduplication and tenant scoping.

## Milestone 2 - IMAP mailbox sync
- [ ] Secure IMAP credential configuration.
- [ ] Connect one company-domain mailbox (e.g. `@certaintyinfotech.com`).
- [ ] Initial sync with UID pagination / batching.
- [ ] Fetch message metadata and safe body text.
- [ ] Store conversation / thread keys when available.
- [ ] Persist sync cursor (`last_sync_at` / UID validity).
- [ ] Manual sync API and periodic polling.
- [ ] Retry and transient error handling.

## Milestone 3 - AI
- [ ] Provider adapter.
- [ ] Prompt versioning.
- [ ] Pydantic validation.
- [ ] Confidence/review rules.
- [ ] Store raw output securely and minimally.
- [ ] Build labelled evaluation set.
- [ ] Measure category precision/recall.

## Milestone 4 - Dashboard
- [ ] React + TypeScript + Vite.
- [ ] Inbox table.
- [ ] Category/priority/review filters.
- [ ] Email detail panel.
- [ ] Classification correction form.
- [ ] Sync status view.

## Milestone 5 - Pilot hardening
- [ ] Authentication and role checks.
- [ ] Audit logs.
- [ ] Backup/restore test.
- [ ] Monitoring and alerting.
- [ ] Rate limits and request validation.
- [ ] Security review.
- [ ] Pilot with a small mailbox subset.

## First task to assign to a coding agent
Implement Milestone 0 and Milestone 1 only. Do not implement IMAP sync or AI until persistence and tests are complete.
