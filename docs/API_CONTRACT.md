# API Contract - `/api/v1`

## Health
`GET /health`
Returns service status and version. Do not expose secrets or infrastructure details.

## Organizations
`POST /api/v1/organizations`
`GET /api/v1/organizations`
`GET /api/v1/organizations/{organization_id}`
`PATCH /api/v1/organizations/{organization_id}`

## Organization-scoped resources
Require header `X-Organization-Id`.

`POST/GET/PATCH /api/v1/users`
`POST/GET/PATCH /api/v1/clients`
`POST/GET/PATCH /api/v1/projects`
`POST/GET /api/v1/mailboxes`

## Emails
`GET /api/v1/emails`
Query params:
- `category` optional
- `priority` optional
- `requires_human_review` optional
- `limit` default 25, max 100
- `cursor` optional

`GET /api/v1/emails/{email_id}`
Returns email metadata, safe body content for authorized users, and current classification.

`POST /api/v1/emails/{email_id}/reprocess`
Queues reprocessing. Requires authenticated user and audit log.

`POST /api/v1/emails/ingest/mock`
Ingests synthetic email data only (no live mailbox access). Idempotent on
`(mailbox_id, external_message_id)` and optional `graph_message_id`.

## Classification correction
`PATCH /api/v1/emails/{email_id}/classification`
Request:
```json
{
  "category": "bug_report",
  "priority": "high",
  "summary": "Shipment status is not updating."
}
```
Only allow editable fields from an explicit allowlist. Record each changed field in `classification_corrections`. Do not overwrite the original AI result without retaining history.

## Mailbox
`GET /api/v1/mailboxes`
Returns connected mailbox metadata and sync health, never credentials.

`POST /api/v1/mailboxes/{mailbox_id}/sync`
Queues a manual IMAP sync.

## Dashboard
`GET /api/v1/dashboard/overview`
Returns counts by category, priority, pending review, and processing status.

## API conventions
- Use UUID path parameters.
- Return consistent error shape.
- Enforce authorization and organization scope.
- Paginate list endpoints.
- Never return IMAP passwords or raw provider credentials.
