# Architecture

## Prototype topology
Company mailbox (e.g. `bhanishi.sharma@certaintyinfotech.com`)
  -> IMAP poll / sync job
  -> enqueue message/mailbox identifier
  -> background worker
  -> IMAP fetch (message + limited thread context)
  -> clean and normalize content
  -> AI provider adapter
  -> Pydantic validation
  -> PostgreSQL
  -> React dashboard

## Local development topology
Run processes natively on the developer machine (no containers):
- FastAPI application (`uvicorn`)
- PostgreSQL (local install / Homebrew / system service)
- Redis (local install; optional until the worker milestone)
- Background worker (add after persistence milestone)
- React/Vite frontend (to be added)

For the first local milestone, API and database are sufficient. Keep the worker interface separate so synchronous local tests can run without Redis.

## Ingestion strategy
Use IMAP to read the configured company mailbox. Prefer UID-based sync and store the last seen UID / sync cursor per mailbox. Poll on an interval (and support a manual sync endpoint). Message bodies from IMAP are untrusted data.

Sync handler:
1. Connect with stored IMAP credentials (never log the password).
2. Select the target folder (usually `INBOX`).
3. Fetch new UIDs since the last cursor.
4. Enqueue each new message for processing and return/finish quickly.
5. Persist using `(mailbox_id, external_message_id)` for idempotency.

## Idempotency
Use a unique key on `(mailbox_id, external_message_id)`. Prefer a stable provider identifier (IMAP UID validity + UID, or `Message-ID` header when reliable). Keep `internet_message_id` as a secondary reference, not the sole unique key when UID-based IDs are available.

## Thread handling
Treat conversation / thread identity as mailbox-scoped. A conversation can contain many emails. For v0.1, store an external conversation key when available (or derive a bounded thread key from subject/references) and optionally fetch a small set of related messages. Avoid repeatedly sending the entire thread to the LLM.

## Reliability
- Retry transient IMAP failures with exponential backoff and jitter.
- Dead-letter permanently failing jobs for inspection.
- Periodically re-sync to recover missed polls.
- Do not require Microsoft 365, Entra, or Graph webhooks.

## Deployment
Start with one AWS Lightsail (or similar) instance running the API and worker as native processes or systemd services behind an HTTPS reverse proxy. Use security-group restrictions, encrypted volumes where available, automated off-instance backups, and a tested restore procedure. Keep secrets in environment variables for development and use a managed secret store for production. Do not require containers for local or initial production deployment.
